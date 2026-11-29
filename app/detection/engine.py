"""Deterministic SQLite correlation of server-recorded employee document outcomes."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from types import SimpleNamespace
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert

from ..extensions import db
from ..models import Alert, AlertContext, AuditEvent, DetectionRule, DetectionSnapshot, User, alert_events, utc_now

ACCESS = ("document.preview", "document.download")
KINDS = ("decoy", "repeated_access", "denied", "downloads")
SEVERITIES = ("low", "medium", "high")
DEFAULTS = (
    ("decoy-access", "Decoy document access", "decoy", "high", 1, 300),
    ("repeated-access", "Repeated document access", "repeated_access", "low", 5, 300),
    ("repeated-denied", "Repeated denied document access", "denied", "medium", 3, 300),
    ("download-burst", "High download activity", "downloads", "medium", 10, 300),
)


def configuration(rule):
    """Only known, bounded configurations execute; booleans are not integers."""
    p = rule.parameters
    if not isinstance(p, dict) or set(p) != {"kind", "threshold", "window_seconds"}:
        raise ValueError("Unsupported rule configuration")
    if p["kind"] not in KINDS or rule.severity not in SEVERITIES:
        raise ValueError("Unsupported rule configuration")
    if type(p["threshold"]) is not int or not 1 <= p["threshold"] <= 100:
        raise ValueError("Threshold must be between 1 and 100")
    if type(p["window_seconds"]) is not int or not 10 <= p["window_seconds"] <= 86400:
        raise ValueError("Window must be between 10 and 86400 seconds")
    if p["kind"] == "decoy" and p["threshold"] != 1:
        raise ValueError("Decoy access threshold must be one")
    return p


def install_defaults():
    """Explicit setup only. Existing configurations are never overwritten."""
    added = 0
    for identifier, name, kind, severity, threshold, seconds in DEFAULTS:
        if db.session.get(DetectionRule, identifier) is None:
            db.session.add(DetectionRule(id=identifier, name=name, severity=severity,
                enabled=True, parameters=dict(kind=kind, threshold=threshold, window_seconds=seconds)))
            added += 1
    db.session.commit()
    return added


def capture_context(event, source="recorded"):
    """Snapshot bounded decision inputs, with content-addressed rule versions."""
    actor = db.session.get(User, event.actor_id) if event.actor_id else None
    document = event.document
    rules = db.session.scalars(select(DetectionRule).where(DetectionRule.enabled.is_(True))
                               .order_by(DetectionRule.id).limit(100)).all()
    versions = []
    for rule in rules:
        values = {"id": rule.id, "name": rule.name, "severity": rule.severity,
                  "enabled": rule.enabled, "parameters": rule.parameters}
        raw = json.dumps(values, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        values["version"] = sha256(raw.encode("utf-8")).hexdigest()
        versions.append(values)
    return {"schema": 1, "source": source, "actor_role": actor.role if actor else None,
            "document_is_decoy": document.is_decoy if document else None,
            "document_sensitivity": document.sensitivity if document else None,
            "document_status": document.status if document else None, "rules": versions}


def evaluate(event, *, current_policy=False):
    """Stage alerts/evidence in the caller's transaction. No audit rows are changed.

    Fixed, epoch-aligned UTC windows give stable deduplication under concurrency
    and replay. A decoy rule instead has one stable alert per qualifying event.
    """
    if (event.action not in ACCESS or event.outcome not in ("success", "denied")
            or event.rule_id is not None or event.document_id is None):
        return 0
    snapshot = db.session.get(DetectionSnapshot, event.id) if not current_policy else None
    context = snapshot.context if snapshot else capture_context(event, "current-policy")
    if context.get("schema") != 1:
        raise ValueError("Unsupported detection snapshot")
    if context["actor_role"] != "employee":
        return 0
    created = 0
    for saved_rule in context["rules"]:
        rule = SimpleNamespace(**saved_rule)
        try:
            p = configuration(rule)
        except ValueError:
            continue
        kind = p["kind"]
        if kind == "decoy":
            if event.outcome != "success" or not context["document_is_decoy"]:
                continue
            evidence = [event]
            key = f"{rule.id}:event:{event.id}"
            reason = "Authorized employee accessed a decoy document. This is a review signal, not proof of malicious intent."
        else:
            expected = "denied" if kind == "denied" else "success"
            if event.outcome != expected or (kind == "downloads" and event.action != "document.download"):
                continue
            seconds = p["window_seconds"]
            epoch = int(event.occurred_at.timestamp())
            start = datetime.fromtimestamp(epoch - epoch % seconds, timezone.utc)
            end = start + timedelta(seconds=seconds)
            statement = select(AuditEvent).where(
                AuditEvent.actor_id == event.actor_id, AuditEvent.rule_id.is_(None),
                AuditEvent.document_id.is_not(None), AuditEvent.outcome == expected,
                AuditEvent.action.in_(("document.download",) if kind == "downloads" else ACCESS),
                AuditEvent.occurred_at >= start, AuditEvent.occurred_at < end,
                AuditEvent.occurred_at <= event.occurred_at)
            scope = "all-documents"
            if kind == "repeated_access":
                statement = statement.where(AuditEvent.document_id == event.document_id)
                scope = event.document_id
            evidence = db.session.scalars(statement.order_by(AuditEvent.occurred_at, AuditEvent.id)
                                          .limit(p["threshold"])).all()
            if len(evidence) < p["threshold"]:
                continue
            key = f"{rule.id}:{event.actor_id}:{scope}:{seconds}:{start.isoformat()}"
            reason = (f"At least {p['threshold']} {kind.replace('_', ' ')} outcomes in UTC window "
                      f"{start.isoformat()} to {end.isoformat()} (end exclusive). "
                      "A threshold signal requires administrator review; it does not establish intent.")
        identifier = str(uuid5(NAMESPACE_URL, "honeyvault:detection:" + key))
        result = db.session.execute(insert(Alert).values(id=identifier, rule_id=rule.id,
            actor_id=event.actor_id, document_id=event.document_id, severity=rule.severity,
            explanation=reason, created_at=utc_now(), review_state="unreviewed")
            .on_conflict_do_nothing(index_elements=["id"]))
        if result.rowcount:
            db.session.execute(insert(alert_events), [dict(alert_id=identifier, event_id=e.id) for e in evidence])
            detail = {"source": context["source"], "actor_role": context["actor_role"],
                      "document_is_decoy": context["document_is_decoy"],
                      "document_sensitivity": context["document_sensitivity"],
                      "document_status": context["document_status"], "rule": saved_rule,
                      "action": event.action, "outcome": event.outcome,
                      "event_utc": event.occurred_at.isoformat(),
                      "window_start": start.isoformat() if kind != "decoy" else None,
                      "window_end": end.isoformat() if kind != "decoy" else None}
            db.session.add(AlertContext(alert_id=identifier, event_id=event.id, context=detail))
            created += 1
    return created
