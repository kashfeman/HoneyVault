"""Real rule evaluation, durable evidence, investigation security and recovery."""
import re
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from test_documents import (
    library,  # noqa: F401 - imported pytest fixture
    login,
    records,
)

from app.detection.engine import configuration, evaluate
from app.extensions import db
from app.models import Alert, AuditEvent, DetectionRule, Document, User, alert_events
from scripts.preview_frontend import create_preview_app

WHEN = datetime(2026, 11, 16, 12, tzinfo=UTC)


def token(response):
    return re.search(r'name="csrf_token" value="([^"]+)"', response.text)[1]


def setup_rule(app, kind="decoy", threshold=1, seconds=300, severity="high"):
    with app.app_context():
        rule = DetectionRule(id="test-rule", name="Test detection rule", severity=severity,
            enabled=True, parameters={'kind': kind, 'threshold': threshold, 'window_seconds': seconds})
        db.session.add(rule)
        db.session.commit()
    return "test-rule"


def add_event(document_id, seconds=0, action="document.preview", outcome="success", actor="employee"):
    user = db.session.scalar(select(User).where(User.username == actor))
    event = AuditEvent(actor_id=user.id, document_id=document_id, occurred_at=WHEN + timedelta(seconds=seconds),
                       action=action, outcome=outcome)
    db.session.add(event)
    db.session.commit()
    return event


def count(model):
    return db.session.scalar(select(func.count()).select_from(model))


@pytest.mark.parametrize("tail,action", [("", "document.preview"), ("/download", "document.download")])
def test_real_decoy_access_creates_linked_utc_alert(library, tail, action):
    setup_rule(library)
    identifier = next(i for i, _, decoy in records(library) if decoy)
    client = login(library)
    before = datetime.now(UTC)
    response = client.get("/employee/documents/" + identifier + tail,
        query_string={"actor_id": "999", "severity": "low", "timestamp": "2000-01-01"})
    assert response.status_code == 200
    assert "test-rule" not in response.text and "decoy" not in response.text.lower()
    with library.app_context():
        alert = db.session.scalar(select(Alert))
        event = db.session.scalar(select(AuditEvent))
        assert alert and count(Alert) == 1
        assert alert.rule_id == "test-rule" and alert.severity == "high"
        assert alert.document_id == event.document_id == identifier
        assert alert.actor_id == event.actor_id == db.session.scalar(select(User.id).where(User.username == "employee"))
        assert event.action == action and event.outcome == "success"
        assert [e.id for e in alert.events] == [event.id]
        assert alert.created_at >= before and alert.created_at.utcoffset() == timedelta(0)
        assert event.occurred_at.utcoffset() == timedelta(0)
        assert "not proof" in alert.explanation
        assert evaluate(event) == 0
        db.session.commit()
        assert count(Alert) == 1 and count(alert_events) == 1


@pytest.mark.parametrize("kind,action,outcome,severity", [
    ("repeated_access", "document.preview", "success", "low"),
    ("denied", "document.preview", "denied", "medium"),
    ("downloads", "document.download", "success", "high"),
])
def test_thresholds_windows_dedup_and_severity(library, kind, action, outcome, severity):
    setup_rule(library, kind, threshold=3, seconds=60, severity=severity)
    identifier = records(library)[0][0]
    with library.app_context():
        for n in (0, 1):
            assert evaluate(add_event(identifier, n, action, outcome)) == 0
            db.session.commit()
        event = add_event(identifier, 2, action, outcome)
        assert evaluate(event) == 1
        db.session.commit()
        assert evaluate(add_event(identifier, 3, action, outcome)) == 0
        db.session.commit()
        alert = db.session.scalar(select(Alert))
        assert alert.severity == severity and len(alert.events) == 3
        assert "end exclusive" in alert.explanation
        assert evaluate(add_event(identifier, 60, action, outcome)) == 0
        assert evaluate(add_event(identifier, 61, action, outcome)) == 0
        assert evaluate(add_event(identifier, 62, action, outcome)) == 1
        db.session.commit()
        assert count(Alert) == 2


def test_scopes_do_not_combine_actors_documents_or_adjacent_windows(library):
    setup_rule(library, "repeated_access", 2, 60)
    first, second = [i for i, _, _ in records(library)][:2]
    with library.app_context():
        assert evaluate(add_event(first, 59)) == 0
        assert evaluate(add_event(first, 60)) == 0
        assert evaluate(add_event(second, 61)) == 0
        assert evaluate(add_event(first, 61, actor="admin")) == 0
        assert evaluate(add_event(first, 62)) == 1
        db.session.commit()
        assert count(Alert) == 1


@pytest.mark.parametrize("kind", ["denied", "downloads"])
def test_cross_document_actor_window_rules(library, kind):
    setup_rule(library, kind, 2)
    first, second = [i for i, _, _ in records(library)][:2]
    action, outcome = ("document.preview", "denied") if kind == "denied" else ("document.download", "success")
    with library.app_context():
        assert evaluate(add_event(first, 0, action, outcome)) == 0
        assert evaluate(add_event(second, 1, action, outcome)) == 1
        db.session.commit()
        assert {e.document_id for e in db.session.scalar(select(Alert)).events} == {first, second}


@pytest.mark.parametrize("action,outcome,actor,known", [
    ("document.list", "success", "employee", True),
    ("document.preview", "unavailable", "employee", True),
    ("document.preview", "error", "employee", True),
    ("document.preview", "denied", "employee", True),
    ("document.preview", "success", "admin", True),
    ("document.preview", "success", "employee", False),
    ("legacy.fixture", "success", "employee", True),
])
def test_non_qualifying_events_never_generate_decoy_alert(library, action, outcome, actor, known):
    setup_rule(library)
    identifier = next(i for i, _, decoy in records(library) if decoy)
    with library.app_context():
        assert evaluate(add_event(identifier if known else None, action=action, outcome=outcome, actor=actor)) == 0
        db.session.commit()
        assert count(Alert) == 0


def test_normal_success_does_not_trigger_decoy_and_disabled_rules_stay_disabled(library):
    setup_rule(library)
    normal = next(i for i, _, decoy in records(library) if not decoy)
    decoy = next(i for i, _, decoy in records(library) if decoy)
    with library.app_context():
        assert evaluate(add_event(normal)) == 0
        db.session.get(DetectionRule, "test-rule").enabled = False
        db.session.commit()
        assert evaluate(add_event(decoy)) == 0
        assert count(Alert) == 0


def test_real_restricted_denials_missing_records_and_no_employee_metadata_leak(library):
    setup_rule(library, "denied", 2)
    identifier = records(library)[0][0]
    with library.app_context():
        document = db.session.get(Document, identifier)
        document.sensitivity = "restricted"
        document.is_decoy = True
        db.session.commit()
    client = login(library)
    for tail in ("", "/download"):
        response = client.get("/employee/documents/" + identifier + tail)
        assert response.status_code == 404
        for text in ("restricted", "decoy", "test-rule", "storage_reference"):
            assert text not in response.text
    with library.app_context():
        assert count(Alert) == 1
    for invalid in (str(uuid4()), "..%5Cprivate.txt", "not-valid"):
        assert client.get("/employee/documents/" + invalid).status_code == 404
    with library.app_context():
        assert count(Alert) == 1
        assert count(AuditEvent) == 5


def test_alert_failure_retains_audit_and_replay_recovers_without_duplicates(library, monkeypatch, caplog):
    setup_rule(library)
    identifier = next(i for i, _, decoy in records(library) if decoy)
    client = login(library)
    original = db.session.execute
    def fail(statement, *args, **kwargs):
        if getattr(statement, "is_insert", False) and statement.table.name == "alert_events":
            raise SQLAlchemyError("PRIVATE-CONTENT-AND-PATH")
        return original(statement, *args, **kwargs)
    with monkeypatch.context() as patch:
        patch.setattr(db.session, "execute", fail)
        response = client.get("/employee/documents/" + identifier)
    assert response.status_code == 200
    assert "PRIVATE-CONTENT-AND-PATH" not in caplog.text + response.text
    assert "audit retained" in caplog.text
    with library.app_context():
        assert count(AuditEvent) == 1 and count(Alert) == count(alert_events) == 0
    runner = library.test_cli_runner()
    args = ["replay-detection", "--mode", "historical", "--since", "2000-01-01T00:00:00Z", "--until", "2100-01-01T00:00:00Z"]
    result = runner.invoke(args=args)
    assert result.exit_code == 0 and "generated 1 new alerts" in result.output
    assert "generated 0 new alerts" in runner.invoke(args=args).output
    with library.app_context():
        assert count(AuditEvent) == count(Alert) == count(alert_events) == 1


def test_review_is_csrf_protected_attributed_atomic_and_idempotent(library, monkeypatch):
    setup_rule(library)
    identifier = next(i for i, _, decoy in records(library) if decoy)
    login(library).get("/employee/documents/" + identifier)
    with library.app_context():
        alert_id = db.session.scalar(select(Alert.id))
    client = login(library, "admin")
    path = "/dashboard/alerts/" + alert_id
    page = client.get(path)
    assert page.status_code == 200 and "not proof" in page.text
    csrf = token(page)
    assert client.get(path + "/review").status_code == 405
    assert client.post(path + "/review").status_code == 400
    with monkeypatch.context() as patch:
        def fail():
            raise SQLAlchemyError("PRIVATE-TRANSACTION")
        patch.setattr(db.session, "commit", fail)
        assert client.post(path + "/review", data={"csrf_token": csrf}).status_code == 503
    with library.app_context():
        assert db.session.get(Alert, alert_id).review_state == "unreviewed"
        assert count(AuditEvent) == 1
    for _ in range(2):
        assert client.post(path + "/review", data={"csrf_token": csrf, "actor_id": "999"}).status_code == 303
    with library.app_context():
        alert = db.session.get(Alert, alert_id)
        assert alert.review_state == "reviewed" and len(alert.events) == 2
        event = db.session.scalar(select(AuditEvent).where(AuditEvent.action == "alert.review"))
        assert event.actor.username == "admin" and event.rule_id == alert.rule_id
        assert event.document_id == identifier and event.outcome == "success"
        event_id = event.id
        assert count(AuditEvent) == 2
    assert alert_id in client.get("/dashboard/events/" + event_id).text
    assert "alert.review" in client.get("/dashboard/events?action=alert.review").text
    assert "Reviewed" in client.get(path).text


@pytest.mark.parametrize("path", ["/dashboard/alerts", "/dashboard/events", "/dashboard/detection-rules",
    "/dashboard/alerts/" + str(UUID(int=1)), "/dashboard/events/" + str(UUID(int=1))])
def test_security_workspace_role_boundaries(library, path):
    assert library.test_client().get(path).location == "/login"
    employee = login(library)
    assert employee.get(path + "?role=admin&actor=1").status_code == 403
    assert login(library, "admin").get(path).status_code in (200, 404)
    if "/alerts/" in path:
        csrf = token(employee.get("/employee"))
        assert employee.post(path + "/review", data={"csrf_token": csrf}).status_code == 403


def test_rule_configuration_validation_and_audit(library):
    setup_rule(library, "repeated_access", 5, 300, "low")
    admin = login(library, "admin")
    csrf = token(admin.get("/dashboard/detection-rules"))
    values = {'csrf_token': csrf, 'rule_id': "test-rule", 'threshold': "3", 'window_seconds': "60", 'severity': "medium", 'enabled': "yes"}
    assert admin.post("/dashboard/detection-rules", data={}).status_code == 400
    for changed in ({'threshold': "0"}, {'threshold': "101"}, {'window_seconds': "9"},
                    {'window_seconds': "86401"}, {'severity': "critical"}, {'kind': "decoy"}, {'enabled': "true"}):
        assert admin.post("/dashboard/detection-rules", data={**values, **changed}).status_code == 400
    assert admin.post("/dashboard/detection-rules", data=values).status_code == 303
    with library.app_context():
        rule = db.session.get(DetectionRule, "test-rule")
        assert configuration(rule) == {'kind': "repeated_access", 'threshold': 3, 'window_seconds': 60}
        assert rule.enabled and rule.severity == "medium"
        event = db.session.scalar(select(AuditEvent))
        assert event.action == "rule.update" and event.actor.username == "admin"
    employee = login(library)
    assert employee.post("/dashboard/detection-rules", data={**values, "csrf_token": token(employee.get("/employee"))}).status_code == 403


def test_default_setup_preserves_existing_rules_and_replay_validation(library):
    runner = library.test_cli_runner()
    assert "Added 4" in runner.invoke(args=["init-detection-rules"]).output
    with library.app_context():
        db.session.get(DetectionRule, "decoy-access").enabled = False
        db.session.commit()
    assert "Added 0" in runner.invoke(args=["init-detection-rules"]).output
    with library.app_context():
        assert count(DetectionRule) == 4 and not db.session.get(DetectionRule, "decoy-access").enabled
        assert count(AuditEvent) == count(Alert) == 0
    for since, until in (("bad", "bad"), ("2026-01-01", "2027-01-01"),
                         ("2026-01-01T00:00:00Z", "2025-01-01T00:00:00Z")):
        assert runner.invoke(args=["replay-detection", "--since", since, "--until", until]).exit_code != 0


def test_search_filter_pagination_ordering_dashboard_and_safe_details(library):
    setup_rule(library)
    identifier = next(i for i, _, decoy in records(library) if decoy)
    with library.app_context():
        document = db.session.get(Document, identifier)
        reference = document.storage_reference
        for n in range(31):
            event = add_event(identifier, n)
            assert evaluate(event) == 1
            db.session.commit()
        newest = db.session.scalar(select(Alert).order_by(Alert.created_at.desc(), Alert.id.desc())).id
        oldest = db.session.scalar(select(Alert).order_by(Alert.created_at, Alert.id)).id
        event_id = db.session.scalar(select(AuditEvent.id).order_by(AuditEvent.occurred_at.desc()))
    client = login(library, "admin")
    page1 = client.get("/dashboard/alerts")
    page2 = client.get("/dashboard/alerts?page=2")
    assert newest in page1.text and oldest not in page1.text
    assert oldest in page2.text and 'rel="next"' not in page2.text
    assert "31" in client.get("/dashboard").text
    assert newest in client.get("/dashboard/alerts?q=" + newest).text
    for suffix in ("?severity=low", "?status=reviewed", "?q=%25", "?q=%27%20OR%201=1--"):
        assert newest not in client.get("/dashboard/alerts" + suffix).text
    history = client.get("/dashboard/events?action=document.preview&outcome=success&actor=1&start=2026-11-16T12:00&end=2026-11-16T12:00")
    assert event_id in history.text
    assert event_id not in client.get("/dashboard/events?q=%25").text
    for base in ("/dashboard/alerts", "/dashboard/events"):
        for page in ("0", "-1", "1001", "x", "9999999999999"):
            assert client.get(base + "?page=" + page).status_code == 400
        assert client.get(base).headers["Cache-Control"] == "no-store"
    assert client.get("/dashboard/alerts?severity=invalid").status_code == 400
    assert client.get("/dashboard/alerts?status=invalid").status_code == 400
    assert client.get("/dashboard/events?start=bad").status_code == 400
    for path in ("/dashboard/alerts/not-valid", "/dashboard/events/not-valid", "/dashboard/alerts/" + str(uuid4())):
        assert client.get(path).status_code == 404
    for path in ("/dashboard", "/dashboard/alerts", "/dashboard/alerts/" + newest,
                 "/dashboard/events", "/dashboard/events/" + event_id):
        text = client.get(path).text
        for secret in (reference, library.config["DOCUMENT_STORAGE_ROOT"], "password_hash", "storage_reference"):
            assert secret not in text
        assert "ALERT-001" not in text and "DEMO-008" not in text
    assert client.post("/dashboard/events/" + event_id, data={"csrf_token": token(page1)}).status_code == 405
    preview = create_preview_app().test_client()
    assert "ALERT-001" in preview.get("/dashboard/alerts").text
    assert preview.get("/dashboard/detection-rules").status_code == 404


def test_concurrent_same_event_has_one_alert_and_one_evidence_link(library):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    setup_rule(library)
    identifier = next(i for i, _, decoy in records(library) if decoy)
    with library.app_context():
        event_id = add_event(identifier).id
    ready = Barrier(2)
    def worker():
        with library.app_context():
            event = db.session.get(AuditEvent, event_id)
            ready.wait(timeout=10)
            created = evaluate(event)
            db.session.commit()
            return created
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: worker(), range(2)))
    assert sorted(results) == [0, 1]
    with library.app_context():
        assert count(Alert) == count(alert_events) == 1


@pytest.mark.parametrize("parameters,severity", [
    ({}, "high"), ([], "high"),
    ({'kind': "decoy", 'threshold': True, 'window_seconds': 300}, "high"),
    ({'kind': "decoy", 'threshold': 2, 'window_seconds': 300}, "high"),
    ({'kind': "decoy", 'threshold': 1, 'window_seconds': 300}, "critical"),
    ({'kind': "execute", 'threshold': 1, 'window_seconds': 300}, "high"),
])
def test_unsupported_legacy_configurations_are_preserved_and_not_executed(library, parameters, severity):
    with library.app_context():
        db.session.add(DetectionRule(id="legacy", name="Legacy", severity=severity, parameters=parameters))
        db.session.commit()
    identifier = next(i for i, _, decoy in records(library) if decoy)
    assert login(library).get("/employee/documents/" + identifier).status_code == 200
    with library.app_context():
        assert count(Alert) == 0 and count(AuditEvent) == 1
        assert db.session.get(DetectionRule, "legacy").parameters == parameters
    assert "Unsupported legacy configuration retained" in login(library, "admin").get("/dashboard/detection-rules").text


def test_detection_commit_failure_keeps_audit_and_recovers(library, monkeypatch):
    setup_rule(library)
    identifier = next(i for i, _, decoy in records(library) if decoy)
    employee = login(library)
    original = db.session.commit
    calls = 0
    def fail_second():
        nonlocal calls
        calls += 1
        if calls == 2:
            raise SQLAlchemyError("PRIVATE-FAILURE")
        return original()
    with monkeypatch.context() as patch:
        patch.setattr(db.session, "commit", fail_second)
        assert employee.get("/employee/documents/" + identifier + "/download").status_code == 200
    with library.app_context():
        assert count(AuditEvent) == 1 and count(Alert) == count(alert_events) == 0
        assert evaluate(db.session.scalar(select(AuditEvent))) == 1
        db.session.commit()
        assert count(Alert) == count(alert_events) == 1


def test_synthetic_creation_to_alert_review_end_to_end_no_content_leak(library):
    from pathlib import Path

    from test_management import create

    assert library.test_cli_runner().invoke(args=["init-detection-rules"]).exit_code == 0
    admin = login(library, "admin")
    response = create(admin, filename="University exercise.txt", classification="decoy")
    assert response.status_code == 303
    identifier = response.location.rsplit("/", 1)[1]
    with library.app_context():
        assert count(Alert) == 0
        document = db.session.get(Document, identifier)
        (Path(library.config["DOCUMENT_STORAGE_ROOT"]) / document.storage_reference).write_text(
            "SYNTHETIC-BODY-CANARY <script>no_execution()</script>", encoding="utf-8")
    employee = login(library)
    page = employee.get("/employee/documents/" + identifier)
    assert page.status_code == 200 and "&lt;script&gt;" in page.text
    with library.app_context():
        assert count(Alert) == 1
        alert_id = db.session.scalar(select(Alert.id))
        event_id = db.session.scalar(select(AuditEvent.id).where(AuditEvent.action == "document.preview"))
    path = "/dashboard/alerts/" + alert_id
    investigation = admin.get(path)
    assert event_id in investigation.text
    assert admin.post(path + "/review", data={"csrf_token": token(investigation)}).status_code == 303
    assert "alert.review" in admin.get("/dashboard/events").text
    for route in ("/dashboard", "/dashboard/alerts", path, "/dashboard/events", "/dashboard/events/" + event_id):
        text = admin.get(route).text
        assert "SYNTHETIC-BODY-CANARY" not in text and "no_execution" not in text
        assert "ALERT-001" not in text
    with library.app_context():
        assert count(AuditEvent) == 3
        assert {e.action for e in db.session.scalars(select(AuditEvent))} == {
            "document.create", "document.preview", "alert.review"}


def test_overview_aggregates_real_counts_and_utc_trends(library, monkeypatch):
    from flask import template_rendered

    setup_rule(library, "repeated_access", 1, severity="low")
    identifier = records(library)[0][0]
    with library.app_context():
        event = add_event(identifier, seconds=0)
        assert evaluate(event) == 1
        db.session.commit()
        alert = db.session.scalar(select(Alert))
        alert.review_state = "reviewed"
        # Another genuine recorded outcome in the prior UTC clock hour.
        add_event(identifier, seconds=-3600, outcome="denied")
        db.session.commit()
    monkeypatch.setattr("app.detection.views.utc_now", lambda: WHEN + timedelta(seconds=60))
    contexts = []
    def capture(sender, template, context, **extra):
        contexts.append(context)
    with template_rendered.connected_to(capture, library):
        assert login(library, "admin").get("/dashboard").status_code == 200
    context = contexts[-1]
    assert context["total"] == 1 and context["unreviewed"] == 0
    assert context["counts"] == {"low": 1}
    assert len(context["records"]) == 2 and len(context["trend"]) == 6
    assert sum(count for _, count in context["trend"]) == 2

@pytest.mark.parametrize("path", ["/dashboard/alert-severity", "/dashboard/recent-events"])
def test_dedicated_dashboard_pages_require_administrator(library, path):
    assert library.test_client().get(path).location == "/login"
    assert login(library).get(path).status_code == 403
    assert login(library, "admin").get(path).status_code == 200


def test_dedicated_pages_show_database_records_and_navigation(library):
    setup_rule(library)
    identifier = next(i for i, _, decoy in records(library) if decoy)
    login(library).get("/employee/documents/" + identifier)
    with library.app_context():
        alert_id = db.session.scalar(select(Alert.id))
        event = db.session.scalar(select(AuditEvent))
        event_id = event.id
    admin = login(library, "admin")
    severity = admin.get("/dashboard/alert-severity")
    assert re.search(r'High</span>\s*<strong class="metric-value">1</strong>', severity.text)
    assert re.search(r'Unreviewed</span>\s*<strong class="metric-value">1</strong>', severity.text)
    assert severity.text.count('class="card metric severity-stat ') == 7
    assert 'aria-current="location">/ Alert Severity</span>' in severity.text
    assert 'severity=high' in severity.text and 'status=unreviewed' in severity.text
    recent = admin.get("/dashboard/recent-events")
    assert event_id in recent.text and "document.preview" in recent.text and "success" in recent.text
    assert 'aria-current="location">/ Recent Events</span>' in recent.text
    assert 'class="card events-card"' in recent.text and 'class="table-scroll"' in recent.text
    assert "employee" in recent.text and "UTC" in recent.text
    assert '/dashboard/alert-severity' in recent.text and '/dashboard/recent-events' in severity.text
    listing = admin.get('/dashboard/alerts')
    assert 'Investigate alert ' + alert_id in listing.text
    detail = admin.get('/dashboard/alerts/' + alert_id)
    assert admin.post('/dashboard/alerts/' + alert_id + '/review', data={'csrf_token': token(detail)}).status_code == 303
    assert re.search(r'Reviewed</span>\s*<strong class="metric-value">1</strong>', admin.get('/dashboard/alert-severity').text)
    assert 'alert.review' in admin.get('/dashboard/recent-events').text
    assert 'Fixed demo fixtures' in admin.get('/dashboard/documents').text
    assert 'demo document library' in admin.get('/dashboard/manage-documents').text