"""Registration and approval against isolated databases and fictional accounts."""
import pytest
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db
from app.models import Alert, AuditEvent, EmployeeRegistration, User
from test_auth import auth_app as auth_app, csrf, sign_in

PASSWORD = 'synthetic-registration-password'
PATH = '/dashboard/employee-accounts'


def register(client, username='applicant', **extra):
    fields = {'csrf_token': csrf(client, '/register'), 'username': username,
              'password': PASSWORD, 'confirmation': PASSWORD}
    fields.update(extra)
    return client.post('/register', data=fields)


@pytest.mark.parametrize('decision', ['approve', 'reject'])
def test_registration_decision_and_access(auth_app, decision):
    applicant = auth_app.test_client()
    assert applicant.get('/register').status_code == 200
    result = register(applicant)
    assert result.status_code == 200 and 'Please wait for administrator approval' in result.text
    assert PASSWORD not in result.text
    with auth_app.app_context():
        user = db.session.scalar(select(User).where(User.username == 'applicant'))
        user_id = user.id
        assert user.role == 'employee' and not user.is_active and user.check_password(PASSWORD)
        assert db.session.get(EmployeeRegistration, user_id).state == 'pending'
        assert db.session.scalars(select(Alert)).all() == []
    assert applicant.post('/login', data={'csrf_token': csrf(applicant), 'username': 'applicant', 'password': PASSWORD}).status_code == 401
    admin = auth_app.test_client()
    sign_in(auth_app, admin, 'administrator')
    page = admin.get(PATH)
    assert 'Pending Employee Requests' in page.text and 'applicant' in page.text and 'PKT' in page.text
    token = csrf(admin, PATH)
    assert admin.post(f'{PATH}/{user_id}/status', data={'csrf_token': token, 'status': 'active'}).status_code == 409
    url = f'{PATH}/{user_id}/decision'
    assert admin.post(url, data={'decision': decision}).status_code == 400
    assert admin.post(url, data={'csrf_token': token, 'decision': decision}).status_code == 303
    assert admin.post(url, data={'csrf_token': token, 'decision': decision}).status_code == 409
    with auth_app.app_context():
        user = db.session.get(User, user_id)
        assert user.is_active == (decision == 'approve')
        assert db.session.get(EmployeeRegistration, user_id).state == ('approved' if decision == 'approve' else 'rejected')
        actor = db.session.scalar(select(User.id).where(User.username == 'administrator'))
        assert db.session.scalar(select(AuditEvent).where(AuditEvent.action == 'account.' + decision)).actor_id == actor
    login = applicant.post('/login', data={'csrf_token': csrf(applicant), 'username': 'applicant', 'password': PASSWORD})
    if decision == 'approve':
        assert login.location == '/employee'
        assert applicant.get('/employee/documents').status_code == 200
        assert applicant.get(PATH).status_code == 403
        assert applicant.post(url, data={'csrf_token': csrf(applicant, '/employee'), 'decision': 'approve'}).status_code == 403
    else:
        assert login.status_code == 401
        assert admin.post(f'{PATH}/{user_id}/status', data={'csrf_token': token, 'status': 'active'}).status_code == 409


def test_validation_duplicates_and_role_forgery(auth_app):
    client = auth_app.test_client()
    assert client.post('/register', data={}).status_code == 400
    assert register(client, confirmation='different').status_code == 400
    assert register(client, password='short', confirmation='short').status_code == 400
    assert register(client, role='admin').status_code == 400
    duplicate = register(client, username='employee')
    assert duplicate.status_code == 400
    other = register(client, username='administrator')
    message = 'Account could not be created. Check the details or contact an administrator.'
    assert other.status_code == 400 and message in duplicate.text and message in other.text


def test_registration_rate_limit(auth_app):
    client = auth_app.test_client()
    for _ in range(5):
        assert register(client, password='short', confirmation='short').status_code == 400
    assert register(client, password='short', confirmation='short').status_code == 429


def test_migration_additive_repeatable_and_rollback(auth_app, monkeypatch):
    with auth_app.app_context():
        before = [(u.username, u.is_active) for u in db.session.scalars(select(User).order_by(User.id))]
        EmployeeRegistration.__table__.drop(db.engine)
    runner = auth_app.test_cli_runner()
    result = runner.invoke(args=['init-employee-registration'])
    assert result.exit_code == 0, result.output
    assert runner.invoke(args=['init-employee-registration']).exit_code == 0
    with auth_app.app_context():
        assert before == [(u.username, u.is_active) for u in db.session.scalars(select(User).order_by(User.id))]
    client = auth_app.test_client()
    token = csrf(client, '/register')
    with monkeypatch.context() as patch:
        patch.setattr(db.session, 'commit', lambda: (_ for _ in ()).throw(SQLAlchemyError()))
        assert client.post('/register', data={'csrf_token': token, 'username': 'failed', 'password': PASSWORD, 'confirmation': PASSWORD}).status_code == 503
    with auth_app.app_context():
        assert db.session.scalar(select(User).where(User.username == 'failed')) is None
