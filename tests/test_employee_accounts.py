"""Administrator employee provisioning with isolated users and storage."""
import re
from sqlalchemy import select

from app.extensions import db
from app.models import AuditEvent, User
from test_auth import auth_app as auth_app, csrf, sign_in

PATH = '/dashboard/employee-accounts'
CREATE = PATH + '/new'
PASSWORD = 'synthetic-password-12345'


def test_create_employee_and_revoke_sessions(auth_app):
    admin = auth_app.test_client()
    assert sign_in(auth_app, admin, 'administrator').location == '/dashboard'
    page = admin.get(PATH)
    assert page.status_code == 200 and '/ Employee accounts' in page.text
    assert 'href="/dashboard/employee-accounts/new"' in page.text
    assert 'name="password"' not in page.text
    form = admin.get(CREATE)
    assert form.status_code == 200 and 'Back to Employee Accounts' in form.text
    token = csrf(admin, CREATE)
    assert admin.post(CREATE, data={'username': 'new.employee', 'password': PASSWORD,
                                  'confirmation': PASSWORD}).status_code == 400
    result = admin.post(CREATE, data={'csrf_token': token, 'username': 'new.employee',
                                    'password': PASSWORD, 'confirmation': PASSWORD})
    assert result.status_code == 303
    page = admin.get(PATH)
    assert 'new.employee' in page.text and PASSWORD not in page.text
    with auth_app.app_context():
        user = db.session.scalar(select(User).where(User.username == 'new.employee'))
        user_id = user.id
        assert user.role == 'employee' and user.check_password(PASSWORD) and user.password_hash != PASSWORD
        assert db.session.scalar(select(AuditEvent).where(AuditEvent.action == 'account.create'))
    employee = auth_app.test_client()
    login_token = csrf(employee)
    assert employee.post('/login', data={'csrf_token': login_token, 'username': 'new.employee', 'password': PASSWORD}).location == '/employee'
    assert employee.get(PATH).status_code == 403
    assert employee.get(CREATE).status_code == 403
    assert employee.post(CREATE, data={'csrf_token': csrf(employee, '/employee'), 'username': 'forged',
                                       'password': PASSWORD, 'confirmation': PASSWORD}).status_code == 403
    status_path = f'{PATH}/{user_id}/status'
    assert employee.post(status_path, data={'csrf_token': csrf(employee, '/employee'), 'status': 'inactive'}).status_code == 403
    assert admin.post(status_path, data={'csrf_token': token, 'status': 'inactive'}).status_code == 303
    assert employee.get('/employee').location == '/login'
    assert admin.post(status_path, data={'csrf_token': token, 'status': 'active'}).status_code == 303
    assert employee.get('/employee').location == '/login'
    assert employee.post('/login', data={'csrf_token': csrf(employee), 'username': 'new.employee', 'password': PASSWORD}).location == '/employee'


def test_validation_admin_protection_and_no_mass_assignment(auth_app):
    admin = auth_app.test_client()
    sign_in(auth_app, admin, 'administrator')
    token = csrf(admin, CREATE)
    for username, password, confirmation in [('employee', PASSWORD, PASSWORD), ('../bad', PASSWORD, PASSWORD),
                                               ('valid.name', 'short', 'short'), ('valid.name', PASSWORD, 'different')]:
        response = admin.post(CREATE, data={'csrf_token': token, 'username': username,
                                        'password': password, 'confirmation': confirmation})
        assert response.status_code == 400 and password not in response.text
    assert admin.post(CREATE, data={'csrf_token': token, 'username': 'new', 'password': PASSWORD,
                                  'confirmation': PASSWORD, 'role': 'admin'}).status_code == 400
    with auth_app.app_context():
        admin_id = db.session.scalar(select(User.id).where(User.username == 'administrator'))
    assert admin.post(f'{PATH}/{admin_id}/status', data={'csrf_token': token, 'status': 'inactive'}).status_code == 404
    assert admin.get('/dashboard').status_code == 200
    anonymous = auth_app.test_client()
    assert anonymous.get(PATH).location == '/login'
    assert anonymous.get(CREATE).location == '/login'


def test_employee_summary_uses_stored_states(auth_app):
    admin = auth_app.test_client()
    sign_in(auth_app, admin, 'administrator')
    page = admin.get(PATH)
    cards = dict(re.findall(r'<h2>(Total employees|Pending|Active|Deactivated)</h2><p class="metric-value">(\d+)</p>', page.text))
    assert cards == {'Total employees': '2', 'Pending': '0', 'Active': '1', 'Deactivated': '1'}
