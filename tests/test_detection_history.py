"""Historical inputs, replay boundaries and additive migration."""
from sqlalchemy import select, func
from app.extensions import db
from app.models import Alert, AlertContext, AuditEvent, DetectionEvaluation, DetectionRule, DetectionSnapshot, Document, User
from test_documents import library, login, records
from test_detection import setup_rule


def test_retry_uses_recorded_rule_role_and_decoy_after_changes(library, monkeypatch):
    setup_rule(library)
    doc_id = next(i for i, _, d in records(library) if d)
    employee = login(library)
    with monkeypatch.context() as patch:
        patch.setattr('app.detection.engine.evaluate', lambda event: (_ for _ in ()).throw(RuntimeError()))
        assert employee.get('/employee/documents/' + doc_id).status_code == 200
    with library.app_context():
        event = db.session.scalar(select(AuditEvent))
        event_id = event.id
        snapshot = db.session.get(DetectionSnapshot, event_id).context
        assert snapshot['actor_role'] == 'employee' and snapshot['document_is_decoy']
        version = snapshot['rules'][0]['version']
        rule = db.session.get(DetectionRule, 'test-rule')
        rule.severity = 'low'
        rule.parameters = {'kind': 'decoy', 'threshold': 1, 'window_seconds': 60}
        db.session.get(Document, doc_id).is_decoy = False
        db.session.get(User, event.actor_id).role = 'admin'
        db.session.commit()
    result = library.test_cli_runner().invoke(args=['recover-detection'])
    assert result.exit_code == 0
    with library.app_context():
        alert = db.session.scalar(select(Alert))
        detail = db.session.get(AlertContext, alert.id).context
        assert alert.severity == 'high' and detail['rule']['version'] == version
        assert detail['rule']['parameters']['window_seconds'] == 300
        assert detail['actor_role'] == 'employee' and detail['document_is_decoy'] is True
        assert detail['source'] == 'recorded'
        alert_id = alert.id
    page = login(library, 'admin').get('/dashboard/alerts/' + alert_id)
    assert version in page.text and 'Recorded decision context' in page.text
    assert library.test_cli_runner().invoke(args=['recover-detection']).exit_code == 0
    with library.app_context():
        assert db.session.scalar(select(func.count()).select_from(Alert)) == 1


def test_historical_mode_refuses_unknown_and_current_mode_labels_alert(library):
    setup_rule(library)
    doc_id = next(i for i, _, d in records(library) if d)
    with library.app_context():
        employee = db.session.scalar(select(User).where(User.username == 'employee'))
        event = AuditEvent(actor_id=employee.id, document_id=doc_id, action='document.preview', outcome='success')
        db.session.add(event)
        db.session.flush()
        db.session.add(DetectionEvaluation(event_id=event.id))
        db.session.commit()
        event_id = event.id
    runner = library.test_cli_runner()
    args = ['--since', '2000-01-01T00:00:00Z', '--until', '2100-01-01T00:00:00Z']
    assert runner.invoke(args=['replay-detection', *args]).exit_code != 0
    result = runner.invoke(args=['replay-detection', '--mode', 'historical', *args])
    assert result.exit_code != 0 and 'context unavailable for 1' in result.output
    with library.app_context():
        assert db.session.get(DetectionEvaluation, event_id).state == 'pending'
        assert db.session.scalar(select(func.count()).select_from(Alert)) == 0
    result = runner.invoke(args=['recover-detection', '--legacy-current-policy'])
    assert result.exit_code == 0
    with library.app_context():
        alert = db.session.scalar(select(Alert))
        assert db.session.get(AlertContext, alert.id).context['source'] == 'current-policy'
        assert db.session.get(DetectionEvaluation, event_id).state == 'completed'
    result = runner.invoke(args=['replay-detection', '--mode', 'current', *args])
    assert result.exit_code == 0 and 'Mode current' in result.output
    with library.app_context():
        assert db.session.scalar(select(func.count()).select_from(Alert)) == 1


def test_history_migration_preserves_events_and_is_repeatable(library):
    assert login(library).get('/employee').status_code == 200
    with library.app_context():
        event_id = db.session.scalar(select(AuditEvent.id))
        db.session.rollback()
        DetectionSnapshot.__table__.drop(db.engine)
        AlertContext.__table__.drop(db.engine)
        db.engine.dispose()
    runner = library.test_cli_runner()
    for _ in range(2):
        result = runner.invoke(args=['init-detection-history'])
        assert result.exit_code == 0, result.output
    with library.app_context():
        assert db.session.scalar(select(func.count()).select_from(DetectionSnapshot)) == 0
        assert db.session.get(AuditEvent, event_id) is not None


def test_threshold_and_window_snapshot_survive_edit_and_historical_replay(library, monkeypatch):
    setup_rule(library, 'repeated_access', threshold=1, seconds=300, severity='medium')
    doc_id = next(i for i, _, _ in records(library))
    employee = login(library)
    with monkeypatch.context() as patch:
        patch.setattr('app.detection.engine.evaluate', lambda event: (_ for _ in ()).throw(RuntimeError()))
        assert employee.get('/employee/documents/' + doc_id).status_code == 200
    with library.app_context():
        rule = db.session.get(DetectionRule, 'test-rule')
        rule.parameters = {'kind': 'repeated_access', 'threshold': 99, 'window_seconds': 60}
        rule.severity = 'low'
        db.session.commit()
    runner = library.test_cli_runner()
    assert runner.invoke(args=['recover-detection']).exit_code == 0
    with library.app_context():
        alert = db.session.scalar(select(Alert))
        assert alert.severity == 'medium'
        context = db.session.get(AlertContext, alert.id).context
        assert context['rule']['parameters']['threshold'] == 1
        assert context['rule']['parameters']['window_seconds'] == 300
        assert context['window_start'] and context['window_end']
    args = ['replay-detection', '--mode', 'historical', '--since', '2000-01-01T00:00:00Z', '--until', '2100-01-01T00:00:00Z']
    result = runner.invoke(args=args)
    assert result.exit_code == 0 and 'generated 0 new alerts' in result.output
    with library.app_context():
        assert db.session.scalar(select(func.count()).select_from(Alert)) == 1


def test_current_replay_creates_explicit_current_policy_context(library):
    setup_rule(library)
    doc_id = next(i for i, _, is_decoy in records(library) if is_decoy)
    with library.app_context():
        user = db.session.scalar(select(User).where(User.username == 'employee'))
        event = AuditEvent(actor_id=user.id, document_id=doc_id, action='document.preview', outcome='success')
        db.session.add(event)
        db.session.commit()
    args = ['replay-detection', '--mode', 'current', '--since', '2000-01-01T00:00:00Z', '--until', '2100-01-01T00:00:00Z']
    result = library.test_cli_runner().invoke(args=args)
    assert result.exit_code == 0 and 'generated 1 new alerts' in result.output
    with library.app_context():
        alert = db.session.scalar(select(Alert))
        assert db.session.get(AlertContext, alert.id).context['source'] == 'current-policy'
