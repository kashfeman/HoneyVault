"""Pakistan time display, UTC filter boundaries, and data-source labels."""
from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from app.extensions import db
from app.models import AuditEvent, User
from app.presentation import pakistan_time, utc_iso
from scripts.preview_frontend import create_preview_app
from test_documents import library, login


def test_pakistan_time_crosses_midnight_and_preserves_historical_dst():
    assert pakistan_time(datetime(2026, 11, 29, 23, 35, tzinfo=UTC)) == '30 Nov 2026, 4:35 AM PKT'
    assert pakistan_time(datetime(2008, 6, 1, 0, 0, tzinfo=UTC)) == '01 Jun 2008, 6:00 AM PKST'
    assert utc_iso('2026-11-30T04:35:00+05:00') == '2026-11-29T23:35:00+00:00'
    with pytest.raises(ValueError):
        pakistan_time(datetime(2026, 11, 29))


def test_audit_display_is_local_while_filters_are_utc(library):
    with library.app_context():
        user = db.session.scalar(select(User).where(User.username == 'employee'))
        event = AuditEvent(actor_id=user.id, action='document.list', outcome='success',
                           occurred_at=datetime(2026, 11, 29, 23, 35, tzinfo=UTC))
        db.session.add(event)
        db.session.commit()
        event_id = event.id
    admin = login(library, 'admin')
    for path in ('/dashboard/events', '/dashboard/recent-events', '/dashboard/document-activity', '/dashboard/events/' + event_id):
        page = admin.get(path)
        assert page.status_code == 200
        assert '30 Nov 2026, 4:35 AM PKT' in page.text
        assert '2026-11-29T23:35:00+00:00' in page.text
    history = admin.get('/dashboard/events?start=2026-11-29T23:35&end=2026-11-29T23:35')
    assert event_id in history.text and 'date filters use UTC' in history.text
    assert event_id not in admin.get('/dashboard/events?start=2026-11-30T00:00').text
    assert event_id in admin.get('/dashboard/document-activity?start=2026-11-29T23:35&end=2026-11-29T23:35').text
    assert login(library).get('/dashboard/events').status_code == 403
    assert library.test_client().get('/dashboard/events').location == '/login'


def test_fixture_database_labels_and_employee_counts(library):
    admin = login(library, 'admin')
    demo = admin.get('/dashboard/documents').text
    assert 'Fixed demo fixtures:' in demo and 'not database documents' in demo
    fixture = admin.get('/dashboard/documents/doc-102').text
    assert 'fixed presentation fixture' in fixture and 'Server-recorded activity' not in fixture
    inventory = admin.get('/dashboard/manage-documents').text
    assert 'Search database documents' in inventory and 'Employee library policy:' in inventory
    employee = login(library)
    home = employee.get('/employee').text
    assert 'Available database documents' in home
    assert 'database documents' in employee.get('/employee/documents').text
    assert 'is_decoy' not in home and 'Restricted' not in home
    preview = create_preview_app().test_client().get('/dashboard').text
    assert 'no authentication' in preview.lower()


def test_alert_time_and_routes_remain_admin_only(library):
    from app.models import Alert, DetectionRule
    with library.app_context():
        rule = DetectionRule(id='pkt-test', name='Synthetic rule', severity='high', enabled=True,
                             parameters={'kind': 'decoy', 'threshold': 1, 'window_seconds': 300})
        db.session.add(rule)
        db.session.flush()
        alert = Alert(rule_id=rule.id, severity='high', explanation='Synthetic test',
                      created_at=datetime(2026, 11, 29, 23, 35, tzinfo=UTC))
        db.session.add(alert)
        db.session.commit()
        alert_id = alert.id
    admin = login(library, 'admin')
    employee = login(library)
    paths = ['/dashboard', '/dashboard/alerts', '/dashboard/alert-severity', '/dashboard/recent-events',
             '/dashboard/events', '/dashboard/document-activity', '/dashboard/detection-rules',
             '/dashboard/manage-documents', '/dashboard/alerts/' + alert_id]
    for path in paths:
        assert admin.get(path).status_code == 200
        assert employee.get(path).status_code == 403
        assert library.test_client().get(path).location == '/login'
    for path in ('/dashboard/alerts', '/dashboard/alerts/' + alert_id):
        text = admin.get(path).text
        assert '30 Nov 2026, 4:35 AM PKT' in text
        assert '2026-11-29T23:35:00+00:00' in text
    assert employee.get('/employee').status_code == 200
    assert employee.get('/employee/documents').status_code == 200
