"""Login, revocable sessions, CSRF and reusable server-side role policy."""
from functools import wraps
from hashlib import sha256
import re
import secrets

import click
from flask import abort, redirect, render_template, request, session, url_for
from flask_login import LoginManager, current_user, login_required, login_user, logout_user
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_wtf.csrf import CSRFProtect, CSRFError
from sqlalchemy import delete, inspect, select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from werkzeug.security import check_password_hash, generate_password_hash

from ..extensions import db
from ..models import AuthSession, AuditEvent, EmployeeRegistration, User, utc_now


def validate_username(username):
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", username):
        raise ValueError("Use 1-80 letters, digits, dots, underscores or hyphens.")


def make_local_user(username, password, role):
    validate_username(username)
    if not 12 <= len(password) <= 1024:
        raise ValueError("Use a password between 12 and 1024 characters.")
    user = User(username=username, role=role)
    user.set_password(password)
    return user


def token_digest(token):
    return sha256(token.encode()).hexdigest()


def revoke_session():
    token = session.get("auth_token")
    if isinstance(token, str):
        db.session.execute(delete(AuthSession).where(AuthSession.token_hash == token_digest(token)))
        db.session.commit()


def role_required(role):
    def decorate(view):
        @wraps(view)
        @login_required
        def guarded(*args, **kwargs):
            if current_user.role != role:
                abort(403)
            return view(*args, **kwargs)
        return guarded
    return decorate


def init_auth(app):
    app.config["AUTHENTICATED_APP"] = True
    if not app.secret_key or len(app.secret_key) < 32:
        app.logger.warning("SECRET_KEY is missing or shorter than 32 characters; authenticated routes will return 503.")
    manager = LoginManager()
    manager.session_protection = "strong"
    manager.init_app(app)
    # Random dummy hash gives unknown users the same expensive verification path.
    dummy_hash = generate_password_hash(secrets.token_urlsafe(32))

    @app.before_request
    def require_auth_configuration():
        if request.endpoint not in ("health", "static", None):
            if not app.secret_key or len(app.secret_key) < 32:
                abort(503)

    csrf = CSRFProtect(app)
    limiter = Limiter(get_remote_address, storage_uri=app.config["RATELIMIT_STORAGE_URI"])
    limiter.init_app(app)

    @manager.user_loader
    def load_user(user_id):
        token = session.get("auth_token")
        if not isinstance(token, str) or not user_id.isdecimal():
            return None
        saved = db.session.get(AuthSession, token_digest(token))
        if not saved or saved.user_id != int(user_id) or saved.expires_at <= utc_now():
            session.clear()
            return None
        user = db.session.get(User, saved.user_id)
        if not user or not user.is_active:
            revoke_session()
            session.clear()
            return None
        return user

    @manager.unauthorized_handler
    def anonymous():
        # Do not echo the original query or path into a redirect URL.
        return redirect(url_for("login"))

    @app.context_processor
    def authenticated_context():
        return {"authenticated_app": True}

    @app.after_request
    def security_headers(response):
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.is_secure:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        return response

    @app.errorhandler(CSRFError)
    def csrf_error(error):
        return render_template("auth/error.html", title="Form expired",
                               message="The form could not be verified. Reload the page and try again."), 400

    for code, title, message in [
        (400, "Invalid request", "Check the supplied filters and try again."),
        (403, "Access denied", "Your account cannot access this workspace."),
        (404, "Page not found", "This page is unavailable."),
        (429, "Please wait", "Too many sign-in attempts. Try again later."),
        (503, "Service unavailable", "The application cannot complete this request. Try again later."),
    ]:
        def safe_error(error, title=title, message=message, code=code):
            return render_template("auth/error.html", title=title, message=message), code
        app.register_error_handler(code, safe_error)

    @app.route("/login", methods=["GET", "POST"])
    @limiter.limit("10 per minute; 50 per hour", methods=["POST"])
    def login():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard" if current_user.role == "admin" else "employee"))
        error = None
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            user = db.session.execute(select(User).where(User.username == username)).scalar_one_or_none() if len(username) <= 80 else None
            valid = (user.check_password(password) if user else check_password_hash(dummy_hash, password)) if len(password) <= 1024 else False
            if valid and user and user.is_active:
                revoke_session()
                session.clear()
                token = secrets.token_urlsafe(32)
                # Opportunistically prune expired authentication records.
                db.session.execute(delete(AuthSession).where(AuthSession.expires_at <= utc_now()))
                db.session.add(AuthSession(token_hash=token_digest(token), user_id=user.id,
                                           expires_at=utc_now() + app.permanent_session_lifetime))
                db.session.commit()
                session["auth_token"] = token
                session.permanent = True
                login_user(user, remember=False, fresh=True)
                # Deliberately ignore all next/role/user parameters. Fixed role landing pages.
                return redirect(url_for("dashboard" if user.role == "admin" else "employee"))
            error = "Unable to sign in. Check your credentials and try again."
        return render_template("auth/login.html", error=error), 401 if error else 200

    @app.post("/logout")
    @login_required
    def logout():
        revoke_session()
        logout_user()
        session.clear()
        return redirect(url_for("login"))

    @app.route("/register", methods=["GET", "POST"])
    @limiter.limit("5 per minute; 20 per hour", methods=["POST"])
    def register():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard" if current_user.role == "admin" else "employee"))
        error = None
        if request.method == "POST":
            if set(request.form) != {"csrf_token", "username", "password", "confirmation"} or request.files or any(len(request.form.getlist(k)) != 1 for k in request.form):
                abort(400)
            password = request.form["password"]
            try:
                if password != request.form["confirmation"]:
                    raise ValueError("Passwords do not match.")
                user = make_local_user(request.form["username"].strip(), password, "employee")
                user.is_active = False
                db.session.add(user)
                db.session.flush()
                db.session.add(EmployeeRegistration(user_id=user.id, state="pending"))
                db.session.commit()
                return render_template("auth/register.html", success=True)
            except ValueError as exc:
                error = str(exc)
            except IntegrityError:
                db.session.rollback()
                error = "Account could not be created. Check the details or contact an administrator."
            except SQLAlchemyError:
                db.session.rollback()
                app.logger.error("Employee registration failed.")
                abort(503)
        return render_template("auth/register.html", error=error), 400 if error else 200

    @app.route("/dashboard/employee-accounts/new", methods=["GET", "POST"], endpoint="employee_create")
    @app.route("/dashboard/employee-accounts", methods=["GET", "POST"])
    @role_required("admin")
    def employee_accounts():
        error = None
        try:
            # Fail before any account changes if the explicit registration migration is missing.
            db.session.execute(select(EmployeeRegistration.user_id).limit(1)).first()
            if request.method == "POST":
                if set(request.form) != {"csrf_token", "username", "password", "confirmation"} or request.files or any(len(request.form.getlist(k)) != 1 for k in request.form):
                    abort(400)
                username = request.form["username"].strip()
                password = request.form["password"]
                try:
                    validate_username(username)
                    if db.session.scalar(select(User.id).where(User.username == username)) is not None:
                        raise ValueError("Username is already in use.")
                    if password != request.form["confirmation"]:
                        raise ValueError("Passwords do not match.")
                    user = make_local_user(username, password, "employee")
                    db.session.add(user)
                    db.session.add(AuditEvent(actor_id=current_user.id, action="account.create", outcome="success"))
                    db.session.commit()
                    return redirect(url_for("employee_accounts"), code=303)
                except ValueError as exc:
                    error = str(exc)
                except IntegrityError:
                    db.session.rollback()
                    error = "Account could not be created; the username may already be in use."
            if request.endpoint == "employee_create" or error:
                return render_template("admin/employee_create.html", error=error), 400 if error else 200
            records = db.session.execute(select(User.id, User.username, User.is_active, EmployeeRegistration.state,
                EmployeeRegistration.registered_at).outerjoin(EmployeeRegistration, EmployeeRegistration.user_id == User.id).where(
                User.role == "employee").order_by(User.username, User.id)).all()
            counts = {"total": len(records),
                      "pending": sum(row.state == "pending" for row in records),
                      "active": sum(bool(row.is_active) and row.state not in ("pending", "rejected") for row in records),
                      "deactivated": sum(not row.is_active and row.state not in ("pending", "rejected") for row in records)}
            return render_template("admin/employee_accounts.html", records=records, counts=counts)
        except SQLAlchemyError:
            db.session.rollback()
            app.logger.error("Employee account operation failed.")
            abort(503)

    @app.post("/dashboard/employee-accounts/<int:user_id>/status")
    @role_required("admin")
    def employee_account_status(user_id):
        if set(request.form) != {"csrf_token", "status"} or request.files or any(len(request.form.getlist(k)) != 1 for k in request.form):
            abort(400)
        status = request.form["status"]
        if status not in ("active", "inactive"):
            abort(400)
        try:
            user = db.session.scalar(select(User).where(User.id == user_id, User.role == "employee"))
            if user is None or user.id == current_user.id:
                abort(404)
            registration = db.session.get(EmployeeRegistration, user_id)
            if registration is not None and registration.state != "approved":
                abort(409)
            active = status == "active"
            if user.is_active != active:
                user.is_active = active
                if not active:
                    db.session.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
                db.session.add(AuditEvent(actor_id=current_user.id, action="account.activate" if active else "account.deactivate", outcome="success"))
                db.session.commit()
            return redirect(url_for("employee_accounts"), code=303)
        except SQLAlchemyError:
            db.session.rollback()
            app.logger.error("Employee account status update failed.")
            abort(503)

    @app.post("/dashboard/employee-accounts/<int:user_id>/decision")
    @role_required("admin")
    def employee_registration_decision(user_id):
        if set(request.form) != {"csrf_token", "decision"} or request.files or any(len(request.form.getlist(k)) != 1 for k in request.form):
            abort(400)
        decision = request.form["decision"]
        if decision not in ("approve", "reject"):
            abort(400)
        try:
            user = db.session.scalar(select(User).where(User.id == user_id, User.role == "employee"))
            if user is None:
                abort(404)
            state = "approved" if decision == "approve" else "rejected"
            changed = db.session.execute(update(EmployeeRegistration).where(EmployeeRegistration.user_id == user_id,
                EmployeeRegistration.state == "pending").values(state=state))
            if changed.rowcount != 1:
                db.session.rollback()
                abort(409)
            user.is_active = decision == "approve"
            db.session.add(AuditEvent(actor_id=current_user.id, action="account." + decision, outcome="success"))
            db.session.commit()
            return redirect(url_for("employee_accounts"), code=303)
        except SQLAlchemyError:
            db.session.rollback()
            app.logger.error("Employee registration decision failed.")
            abort(503)

    @app.cli.command("init-employee-registration")
    def init_employee_registration():
        """Explicitly add registration state to an existing initialized SQLite database."""
        try:
            schema = inspect(db.engine)
            if db.engine.dialect.name != "sqlite" or not schema.has_table("user"):
                raise click.ClickException("An initialized SQLite database is required; no changes made.")
            with db.engine.begin() as connection:
                EmployeeRegistration.__table__.create(connection, checkfirst=True)
            schema = inspect(db.engine)
            columns = {c["name"]: c for c in schema.get_columns("employee_registration")}
            with db.engine.connect() as connection:
                connection.exec_driver_sql("SELECT name FROM sqlite_master WHERE name = 'employee_registration'").all()
                fks = connection.exec_driver_sql('PRAGMA foreign_key_list("employee_registration")').all()
            checks = {c["name"] for c in schema.get_check_constraints("employee_registration")}
            if (set(columns) != {"user_id", "state", "registered_at"} or any(c["nullable"] for c in columns.values())
                or schema.get_pk_constraint("employee_registration")["constrained_columns"] != ["user_id"]
                or not any(f[2] == "user" and f[3] == "user_id" and f[4] == "id" for f in fks)
                or "valid_registration_state" not in checks):
                raise click.ClickException("Incompatible registration table; operator review required.")
        except SQLAlchemyError:
            raise click.ClickException("Registration setup failed; inspect the database before retrying.") from None
        click.echo("Employee registration table is ready; existing accounts were not changed.")

    @app.cli.command("create-user")
    @click.option("--username", prompt=True)
    @click.option("--role", type=click.Choice(["admin", "employee"]), default="employee", show_default=True)
    def create_user(username, role):
        """Create a synthetic local account. Passwords are accepted only by hidden prompt."""
        try:
            validate_username(username)
        except ValueError as exc:
            raise click.ClickException(str(exc)) from None
        if db.session.execute(select(User.id).where(User.username == username)).first():
            raise click.ClickException("Username is already in use; no changes made.")
        password = click.prompt("Password", hide_input=True, confirmation_prompt=True)
        try:
            user = make_local_user(username, password, role)
        except ValueError as exc:
            raise click.ClickException(str(exc)) from None
        db.session.add(user)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            raise click.ClickException("Account could not be created; no changes made.") from None
        click.echo("Local account created.")
