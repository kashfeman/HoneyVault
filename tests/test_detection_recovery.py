"""Fault and concurrency coverage for durable detection recovery."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from app import create_app
from app.detection.recovery import process_evaluation
from app.extensions import db
from app.models import Alert, AuditEvent, DetectionEvaluation, alert_events
from test_detection import setup_rule, token
from test_documents import library, login, records


def decoy(app):
    return next(identifier for identifier, _, is_decoy in records(app) if is_decoy)


def count(model):
    return db.session.scalar(select(func.count()).select_from(model))


def test_additive_migration_is_idempotent_and_preserves_legacy_rows(library):
    employee = login(library)
    employee.get('/employee')
    with library.app_context():
        original = db.session.scalar(select(AuditEvent.id))
        db.session.rollback()
        DetectionEvaluation.__table__.drop(db.engine)
        db.engine.dispose()
    runner = library.test_cli_runner()
    for _ in range(2):
        assert runner.invoke(args=['init-detection-recovery']).exit_code == 0
    with library.app_context():
        assert db.session.get(AuditEvent, original) is not None
        assert count(DetectionEvaluation) == 0


def test_migration_refuses_uninitialized_database(tmp_path):
    app = create_app({'TESTING': True, 'SQLALCHEMY_DATABASE_URI': 'sqlite:///' + (tmp_path / 'empty.sqlite3').as_posix()})
    assert app.test_cli_runner().invoke(args=['init-detection-recovery']).exit_code != 0
    with app.app_context():
        from sqlalchemy import inspect
        assert not inspect(db.engine).has_table('detection_evaluation')


@pytest.mark.parametrize('failure', ['exception', 'database'])
def test_failed_evaluation_is_visible_and_recovers_after_restart(library, monkeypatch, caplog, failure):
    setup_rule(library)
    identifier = decoy(library)
    client = login(library)
    def fail(event):
        raise (RuntimeError if failure == 'exception' else SQLAlchemyError)('PRIVATE-FAILURE')
    with monkeypatch.context() as patch:
        patch.setattr('app.detection.engine.evaluate', fail)
        assert client.get('/employee/documents/' + identifier).status_code == 200
    assert 'PRIVATE-FAILURE' not in caplog.text
    with library.app_context():
        event = db.session.scalar(select(AuditEvent))
        event_id = event.id
        assert db.session.get(DetectionEvaluation, event_id).state == 'failed'
        assert count(Alert) == 0
    admin = login(library, 'admin')
    assert 'Failed: 1' in admin.get('/dashboard').text
    assert login(library).get('/dashboard').status_code == 403
    # A fresh factory and session reconnect to the same isolated database.
    restarted = create_app(dict(library.config))
    result = restarted.test_cli_runner().invoke(args=['recover-detection', '--limit', '1'])
    assert result.exit_code == 0 and 'Completed 1' in result.output
    assert restarted.test_cli_runner().invoke(args=['recover-detection']).exit_code == 0
    with restarted.app_context():
        assert db.session.get(DetectionEvaluation, event_id).state == 'completed'
        assert count(AuditEvent) == count(Alert) == count(alert_events) == 1
        db.engine.dispose()


def test_failure_status_write_failure_leaves_pending_durable(library, monkeypatch):
    setup_rule(library)
    client = login(library)
    original = db.session.execute
    def fail(statement, *args, **kwargs):
        if getattr(statement, 'is_update', False) and statement.table.name == 'detection_evaluation':
            raise SQLAlchemyError('PRIVATE')
        return original(statement, *args, **kwargs)
    with monkeypatch.context() as patch:
        patch.setattr(db.session, 'execute', fail)
        assert client.get('/employee/documents/' + decoy(library)).status_code == 200
    with library.app_context():
        work = db.session.scalar(select(DetectionEvaluation))
        assert work.state == 'pending' and count(AuditEvent) == 1
    assert library.test_cli_runner().invoke(args=['recover-detection']).exit_code == 0
    with library.app_context():
        assert count(Alert) == count(alert_events) == 1


def test_concurrent_retry_does_not_duplicate_alert_or_review(library, monkeypatch):
    setup_rule(library)
    client = login(library)
    with monkeypatch.context() as patch:
        patch.setattr('app.detection.engine.evaluate', lambda event: (_ for _ in ()).throw(RuntimeError()))
        assert client.get('/employee/documents/' + decoy(library)).status_code == 200
    with library.app_context():
        event_id = db.session.scalar(select(DetectionEvaluation.event_id))
    barrier = Barrier(2)
    def worker():
        with library.app_context():
            barrier.wait(timeout=10)
            return process_evaluation(event_id)[0]
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: worker(), range(2))) == ['completed', 'skipped']
    with library.app_context():
        alert_id = db.session.scalar(select(Alert.id))
        assert count(Alert) == count(alert_events) == 1
    admin = login(library, 'admin')
    detail = admin.get('/dashboard/alerts/' + alert_id)
    for _ in range(2):
        assert admin.post('/dashboard/alerts/' + alert_id + '/review', data={'csrf_token': token(detail)}).status_code == 303
    assert library.test_cli_runner().invoke(args=['recover-detection']).exit_code == 0
    with library.app_context():
        assert count(Alert) == 1 and count(alert_events) == 2
        assert db.session.scalar(select(func.count()).select_from(AuditEvent).where(AuditEvent.action == 'alert.review')) == 1


def test_crash_after_audit_commit_is_recovered_in_bounded_batches(library):
    setup_rule(library)
    client = login(library)
    # Simulate termination after each atomic audit/work commit and before evaluation.
    from unittest.mock import patch
    with patch('app.detection.recovery.process_evaluation', return_value=('skipped', 0)):
        for _ in range(2):
            assert client.get('/employee/documents/' + decoy(library)).status_code == 200
    with library.app_context():
        assert count(AuditEvent) == count(DetectionEvaluation) == 2
        assert count(Alert) == 0
    runner = library.test_cli_runner()
    assert 'Completed 1' in runner.invoke(args=['recover-detection', '--limit', '1']).output
    with library.app_context():
        assert db.session.scalar(select(func.count()).select_from(DetectionEvaluation).where(DetectionEvaluation.state == 'pending')) == 1
    assert 'Completed 1' in runner.invoke(args=['recover-detection', '--limit', '1']).output
    with library.app_context():
        assert count(AuditEvent) == count(Alert) == count(alert_events) == 2


def test_work_insert_failure_blocks_delivery_and_rolls_back_audit(library, monkeypatch):
    client = login(library)
    original = db.session.commit
    def fail():
        if any(isinstance(item, DetectionEvaluation) for item in db.session.new):
            raise SQLAlchemyError('PRIVATE')
        return original()
    with monkeypatch.context() as patch:
        patch.setattr(db.session, 'commit', fail)
        assert client.get('/employee/documents/' + decoy(library)).status_code == 503
    with library.app_context():
        assert count(AuditEvent) == count(DetectionEvaluation) == 0


def test_recovery_failure_returns_nonzero_and_keeps_retryable_work(library, monkeypatch):
    client = login(library)
    with monkeypatch.context() as patch:
        patch.setattr('app.detection.engine.evaluate', lambda event: (_ for _ in ()).throw(RuntimeError('PRIVATE')))
        assert client.get('/employee/documents/' + decoy(library)).status_code == 200
        result = library.test_cli_runner().invoke(args=['recover-detection'])
        assert result.exit_code != 0 and 'failed 1' in result.output and 'PRIVATE' not in result.output
    with library.app_context():
        work = db.session.scalar(select(DetectionEvaluation))
        assert work.state == 'failed' and work.attempts == 2 and count(AuditEvent) == 1
    assert library.test_cli_runner().invoke(args=['recover-detection']).exit_code == 0
