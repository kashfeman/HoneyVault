"""Separate accounts retain role, session and audit identity isolation."""
import secrets

from sqlalchemy import select

from app.extensions import db
from app.models import Alert, AuditEvent, Document, User
from test_auth import auth_app as auth_app, csrf, sign_in
from test_detection import setup_rule


def test_multiple_accounts_sessions_and_audited_decoy(auth_app):
    names = {'admin_a': 'admin', 'admin_b': 'admin',
             'employee_a': 'employee', 'employee_b': 'employee'}
    with auth_app.app_context():
        for name, role in names.items():
            password = secrets.token_urlsafe(24)
            auth_app.test_passwords[name] = password
            user = User(username=name, role=role)
            user.set_password(password)
            db.session.add(user)
        db.session.commit()
        doc_id = db.session.scalar(select(Document.id).where(Document.is_decoy.is_(True)))
    setup_rule(auth_app)
    clients = {name: auth_app.test_client() for name in names}
    for name, role in names.items():
        result = sign_in(auth_app, clients[name], name)
        assert result.location == ('/dashboard' if role == 'admin' else '/employee')
        assert clients[name].get('/dashboard').status_code == (200 if role == 'admin' else 403)
    cookies = [c.get_cookie(auth_app.config['SESSION_COOKIE_NAME']).value for c in clients.values()]
    assert len(set(cookies)) == 4
    for name in ('employee_a', 'employee_b'):
        assert clients[name].get('/employee/documents/' + doc_id).status_code == 200
    with auth_app.app_context():
        actors = dict(db.session.execute(select(User.username, User.id).where(User.username.in_(names))).all())
        events = db.session.scalars(select(AuditEvent).where(
            AuditEvent.document_id == doc_id, AuditEvent.action == 'document.preview')).all()
        assert {e.actor_id for e in events} == {actors['employee_a'], actors['employee_b']}
        alerts = db.session.scalars(select(Alert).where(Alert.document_id == doc_id)).all()
        assert {a.actor_id for a in alerts} == {actors['employee_a'], actors['employee_b']}
        alert_id = alerts[0].id
        assert db.session.scalar(select(User).where(User.username == 'admin_a')).password_hash != auth_app.test_passwords['admin_a']
        assert db.session.scalar(select(User).where(User.username == 'admin_a')).check_password(auth_app.test_passwords['admin_b']) is False
    assert clients['admin_a'].get('/dashboard/alerts/' + alert_id).status_code == 200
    employee_a = clients['employee_a']
    old_cookie = employee_a.get_cookie(auth_app.config['SESSION_COOKIE_NAME']).value
    assert employee_a.post('/logout', data={'csrf_token': csrf(employee_a, '/employee')}).location == '/login'
    replay = auth_app.test_client()
    replay.set_cookie(auth_app.config['SESSION_COOKIE_NAME'], old_cookie)
    assert replay.get('/employee').location == '/login'
    assert clients['employee_b'].get('/employee').status_code == 200
    with auth_app.app_context():
        db.session.get(User, actors['admin_b']).is_active = False
        db.session.commit()
    assert clients['admin_b'].get('/dashboard').location == '/login'
    assert clients['admin_a'].get('/dashboard').status_code == 200
