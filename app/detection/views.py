"""Administrator-only database views. Public fixture endpoints stay separate."""
from datetime import timedelta
from functools import wraps
from uuid import UUID

from flask import abort, current_app, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import String, cast, func, or_, select, update
from sqlalchemy.exc import SQLAlchemyError

from ..auth import role_required
from ..extensions import db
from ..models import Alert, AlertContext, AuditEvent, DetectionEvaluation, DetectionRule, Document, User, alert_events, utc_now
from .engine import ACCESS, SEVERITIES, configuration

SIZE = 25


def administrator(view):
    @wraps(view)
    def safe(*args, **kwargs):
        try:
            return view(*args, **kwargs)
        except SQLAlchemyError:
            db.session.rollback()
            current_app.logger.error("Security workspace database operation failed.")
            abort(503)
    return role_required("admin")(safe)


def identifier(value):
    try:
        if str(UUID(value)) != value:
            abort(404)
    except (ValueError, AttributeError):
        abort(404)
    return value


def page_number():
    raw = request.args.get("page", "1")
    if len(raw) > 4 or not raw.isascii() or not raw.isdecimal() or not 1 <= int(raw) <= 1000:
        abort(400)
    return int(raw)


def event_query():
    return select(AuditEvent.id, AuditEvent.occurred_at.label("timestamp"),
        AuditEvent.actor_id, User.username, AuditEvent.document_id, Document.filename,
        AuditEvent.action, AuditEvent.outcome).outerjoin(User, User.id == AuditEvent.actor_id
        ).outerjoin(Document, Document.id == AuditEvent.document_id)


def alert_query():
    return select(Alert.id, Alert.created_at.label("timestamp"), Alert.actor_id, User.username,
        Alert.document_id, Document.filename, Alert.rule_id, DetectionRule.name.label("rule_name"),
        Alert.severity, Alert.review_state, Alert.explanation).outerjoin(User, User.id == Alert.actor_id
        ).outerjoin(Document, Document.id == Alert.document_id).join(DetectionRule, DetectionRule.id == Alert.rule_id)


def paginated(statement, endpoint, filters, **kwargs):
    page = page_number()
    rows = db.session.execute(statement.offset((page - 1) * SIZE).limit(SIZE + 1)).mappings().all()
    return dict(records=rows[:SIZE], page=page,
        previous=url_for(endpoint, **kwargs, **filters, page=page - 1) if page > 1 else None,
        following=url_for(endpoint, **kwargs, **filters, page=page + 1) if len(rows) > SIZE and page < 1000 else None,
        capped=page == 1000 and len(rows) > SIZE)


@administrator
def alerts():
    filters = {key: request.args.get(key, "").strip()[:120] for key in ("q", "severity", "status")}
    query = alert_query()
    for key, choices, column in (("severity", SEVERITIES + ("critical",), Alert.severity),
                                ("status", ("unreviewed", "reviewed"), Alert.review_state)):
        if filters[key]:
            if filters[key] not in choices:
                abort(400)
            query = query.where(column == filters[key])
    if filters["q"]:
        query = query.where(or_(*(c.icontains(filters["q"], autoescape=True) for c in (
            Alert.id, User.username, cast(Alert.actor_id, String), Document.filename,
            Alert.document_id, DetectionRule.name, Alert.rule_id, Alert.explanation))))
    data = paginated(query.order_by(Alert.created_at.desc(), Alert.id.desc()), "admin_preview.alerts", filters)
    return render_template("security/list.html", kind="alerts", filters=filters, **data)


@administrator
def history():
    filters = {key: request.args.get(key, "").strip()[:120] for key in ("q", "action", "outcome", "actor", "document", "start", "end")}
    query = event_query()
    for key, column in (("action", AuditEvent.action), ("outcome", AuditEvent.outcome)):
        if filters[key]:
            query = query.where(column == filters[key])
    if filters["actor"]:
        value = filters["actor"]
        if not value.isascii() or not value.isdecimal() or len(value) > 10 or int(value) < 1:
            abort(400)
        query = query.where(AuditEvent.actor_id == int(value))
    if filters["document"]:
        identifier(filters["document"])
        query = query.where(AuditEvent.document_id == filters["document"])
    from datetime import datetime, timezone
    bounds = {}
    for key in ("start", "end"):
        if filters[key]:
            try:
                if len(filters[key]) != 16:
                    raise ValueError
                bounds[key] = datetime.strptime(filters[key], "%Y-%m-%dT%H:%M").replace(tzinfo=timezone.utc)
            except ValueError:
                abort(400)
    if "start" in bounds and "end" in bounds and bounds["start"] > bounds["end"]:
        abort(400)
    if "start" in bounds:
        query = query.where(AuditEvent.occurred_at >= bounds["start"])
    if "end" in bounds:
        query = query.where(AuditEvent.occurred_at <= bounds["end"].replace(second=59, microsecond=999999))
    if filters["q"]:
        query = query.where(or_(*(c.icontains(filters["q"], autoescape=True) for c in (
            AuditEvent.id, User.username, cast(AuditEvent.actor_id, String), AuditEvent.document_id,
            Document.filename, AuditEvent.action, AuditEvent.outcome))))
    data = paginated(query.order_by(AuditEvent.occurred_at.desc(), AuditEvent.id.desc()), "admin_preview.events", filters)
    return render_template("security/list.html", kind="events", filters=filters, **data)


@administrator
def investigation(alert_id):
    record = db.session.execute(alert_query().where(Alert.id == identifier(alert_id))).mappings().one_or_none()
    if record is None:
        abort(404)
    query = event_query().join(alert_events, alert_events.c.event_id == AuditEvent.id).where(
        alert_events.c.alert_id == alert_id).order_by(AuditEvent.occurred_at, AuditEvent.id)
    data = paginated(query, "admin_preview.alert_detail", {}, alert_id=alert_id)
    return render_template("security/detail.html", kind="alert", record=record, related=[],
                           decision=db.session.get(AlertContext, alert_id), **data)


@administrator
def event_detail(event_id):
    record = db.session.execute(event_query().where(AuditEvent.id == identifier(event_id))).mappings().one_or_none()
    if record is None:
        abort(404)
    related = db.session.execute(alert_query().join(alert_events, alert_events.c.alert_id == Alert.id)
        .where(alert_events.c.event_id == event_id).order_by(Alert.created_at, Alert.id).limit(100)).mappings().all()
    return render_template("security/detail.html", kind="event", record=record, related=related,
                           records=[], previous=None, following=None, capped=False)


@administrator
def review(alert_id):
    alert = db.session.get(Alert, identifier(alert_id))
    if alert is None:
        abort(404)
    result = db.session.execute(update(Alert).where(Alert.id == alert_id, Alert.review_state == "unreviewed")
        .values(review_state="reviewed").execution_options(synchronize_session=False))
    if result.rowcount:
        event = AuditEvent(actor_id=current_user.id, document_id=alert.document_id, rule_id=alert.rule_id,
                           action="alert.review", outcome="success")
        db.session.add(event)
        db.session.flush()
        db.session.execute(alert_events.insert().values(alert_id=alert_id, event_id=event.id))
    db.session.commit()
    return redirect(url_for("admin_preview.alert_detail", alert_id=alert_id), code=303)


@administrator
def rules():
    error = None
    if request.method == "POST":
        allowed = {"csrf_token", "rule_id", "threshold", "window_seconds", "severity", "enabled"}
        if set(request.form) - allowed or request.files or any(len(request.form.getlist(k)) != 1 for k in request.form):
            abort(400)
        rule = db.session.get(DetectionRule, request.form.get("rule_id", "")[:80])
        if rule is None:
            abort(404)
        try:
            existing = configuration(rule)
            for key in ("threshold", "window_seconds"):
                value = request.form.get(key, "")
                if len(value) > 6 or not value.isascii() or not value.isdecimal():
                    raise ValueError("Use bounded whole numbers")
            if request.form.get("enabled", "") not in ("", "yes"):
                raise ValueError("Invalid enabled setting")
            candidate = DetectionRule(parameters=dict(kind=existing["kind"],
                threshold=int(request.form["threshold"]), window_seconds=int(request.form["window_seconds"])),
                severity=request.form.get("severity", ""))
            configuration(candidate)
        except ValueError as exc:
            error = str(exc)
        else:
            rule.parameters = candidate.parameters
            rule.severity = candidate.severity
            rule.enabled = request.form.get("enabled") == "yes"
            db.session.add(AuditEvent(actor_id=current_user.id, rule_id=rule.id, action="rule.update", outcome="success"))
            db.session.commit()
            return redirect(url_for("detection_rules"), code=303)
    records = db.session.scalars(select(DetectionRule).order_by(DetectionRule.id).limit(100)).all()
    supported = set()
    for rule in records:
        try:
            configuration(rule)
            supported.add(rule.id)
        except ValueError:
            pass
    return render_template("security/rules.html", rules=records, supported=supported, error=error), 400 if error else 200


@administrator
def overview():
    counts = dict(db.session.execute(select(Alert.severity, func.count()).group_by(Alert.severity)).all())
    recovery = dict(db.session.execute(select(DetectionEvaluation.state, func.count()).group_by(DetectionEvaluation.state)).all())
    unreviewed = db.session.scalar(select(func.count()).select_from(Alert).where(Alert.review_state == "unreviewed"))
    recent = db.session.execute(event_query().where(AuditEvent.action.in_(("document.list",) + ACCESS))
        .order_by(AuditEvent.occurred_at.desc(), AuditEvent.id.desc()).limit(10)).mappings().all()
    now = utc_now()
    start = now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=23)
    hourly = dict(db.session.execute(select(func.strftime("%Y-%m-%dT%H", AuditEvent.occurred_at), func.count())
        .where(AuditEvent.action.in_(("document.list",) + ACCESS), AuditEvent.occurred_at >= start,
               AuditEvent.occurred_at <= now).group_by(func.strftime("%Y-%m-%dT%H", AuditEvent.occurred_at))).all())
    trend = [(start + timedelta(hours=n), sum(hourly.get(
        (start + timedelta(hours=h)).strftime("%Y-%m-%dT%H"), 0) for h in range(n, n + 4)))
        for n in range(0, 24, 4)]
    trend_details = [(time, count, min(time + timedelta(hours=4), now), index == 5)
                     for index, (time, count) in enumerate(trend)]
    return render_template("security/overview.html", counts=counts, total=sum(counts.values()),
        unreviewed=unreviewed, recovery=recovery, records=recent, trend=trend, trend_details=trend_details,
        maximum=max([count for _, count in trend] + [1]), now=now)


@administrator
def alert_severity():
    counts = dict(db.session.execute(select(Alert.severity, func.count()).group_by(Alert.severity)).all())
    states = dict(db.session.execute(select(Alert.review_state, func.count()).group_by(Alert.review_state)).all())
    return render_template("security/severity.html", counts=counts, states=states,
                           total=sum(counts.values()))


@administrator
def recent_events():
    records = db.session.execute(event_query().order_by(
        AuditEvent.occurred_at.desc(), AuditEvent.id.desc()).limit(25)).mappings().all()
    return render_template("security/recent_events.html", records=records)


def register_security(app):
    for endpoint, view in (("alerts", alerts), ("alert_detail", investigation), ("events", history), ("event_detail", event_detail)):
        app.view_functions["admin_preview." + endpoint] = view
    app.add_url_rule("/dashboard", "dashboard", overview)
    app.add_url_rule("/dashboard/alert-severity", "alert_severity", alert_severity)
    app.add_url_rule("/dashboard/recent-events", "recent_events", recent_events)
    app.add_url_rule("/dashboard/alerts/<alert_id>/review", "alert_review", review, methods=["POST"])
    app.add_url_rule("/dashboard/detection-rules", "detection_rules", rules, methods=["GET", "POST"])
