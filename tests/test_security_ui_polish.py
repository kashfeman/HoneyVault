"""Presentation regressions on isolated authenticated workspaces."""
from app.extensions import db
from app.models import AuditEvent, DetectionRule
from test_documents import library, login


def test_empty_activity_and_alerts_are_explained_without_fixtures(library):
    admin = login(library, 'admin')
    overview = admin.get('/dashboard')
    assert overview.status_code == 200
    assert 'No document activity recorded in the last 24 UTC clock hours.' in overview.text
    assert 'class="bar-chart"' not in overview.text
    alerts = admin.get('/dashboard/alerts')
    assert 'No security alerts have been generated yet.' in alerts.text
    filtered = admin.get('/dashboard/alerts?severity=high')
    assert 'No alerts match these filters.' in filtered.text
    assert 'ALERT-001' not in alerts.text


def test_severity_icons_rules_labels_and_sidebar_location(library):
    with library.app_context():
        db.session.add(DetectionRule(id='ui-rule', name='UI test rule', severity='high', enabled=True,
                                    parameters={'kind': 'decoy', 'threshold': 1, 'window_seconds': 300}))
        db.session.commit()
    admin = login(library, 'admin')
    severity = admin.get('/dashboard/alert-severity').text
    assert severity.count('&rarr;') == 7 and 'aria-current="location">/ Alert Severity' in severity
    rules = admin.get('/dashboard/detection-rules').text
    assert 'class="rule-toggle"' in rules and 'name="enabled" type="checkbox"' in rules
    assert 'name="csrf_token"' in rules
    assert 'aria-current="page">Detection rules</a>' in rules
    demo = admin.get('/dashboard/documents').text
    assert 'href="/dashboard/documents" aria-current="page"' in demo
    css = admin.get('/static/css/admin.css').text
    assert '.rule-toggle input[type="checkbox"]' in css
    assert '.events-card table { min-width:' in css
    assert '.security-detail dd' in css
