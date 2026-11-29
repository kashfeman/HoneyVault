"""Exercise the presentation workflow against isolated application resources."""
from sqlalchemy import select

from app.extensions import db
from app.models import Alert, AuditEvent
from test_detection import setup_rule, token
from test_documents import library, login  # noqa: F401 - pytest fixture
from test_management import create


def test_synthetic_decoy_presentation_workflow(library):
    setup_rule(library)
    admin = login(library, 'admin')
    response = create(admin, filename='Presentation example.txt', classification='decoy')
    assert response.status_code == 303
    document_id = response.location.rsplit('/', 1)[1]

    employee = login(library)
    assert employee.get('/dashboard').status_code == 403
    assert employee.get('/dashboard/alerts').status_code == 403
    assert employee.get('/employee/documents/' + document_id).status_code == 200

    with library.app_context():
        event = db.session.scalar(select(AuditEvent).where(
            AuditEvent.document_id == document_id, AuditEvent.action == 'document.preview'))
        alert = db.session.scalar(select(Alert).where(Alert.document_id == document_id))
        assert event.outcome == 'success' and alert.review_state == 'unreviewed'
        assert event.id in [item.id for item in alert.events]
        event_id, alert_id = event.id, alert.id

    detail = admin.get('/dashboard/alerts/' + alert_id)
    assert detail.status_code == 200 and document_id in detail.text
    assert admin.post('/dashboard/alerts/' + alert_id + '/review',
                      data={'csrf_token': token(detail)}).status_code == 303
    with library.app_context():
        assert db.session.get(Alert, alert_id).review_state == 'reviewed'
        assert db.session.scalar(select(AuditEvent).where(AuditEvent.action == 'alert.review'))
    assert event_id in admin.get('/dashboard/events').text
    overview = admin.get('/dashboard')
    assert overview.status_code == 200
    assert 'Generated alerts' in overview.text and 'Unreviewed alerts' in overview.text
    assert '<p class="metric-value">1</p>' in overview.text
    assert '<p class="metric-value">0</p>' in overview.text
