"""Transactional processing of durable, retryable detection work."""
from sqlalchemy import update
from flask import current_app

from ..extensions import db
from ..models import AuditEvent, DetectionEvaluation, utc_now


def process_evaluation(event_id):
    """Return (status, created). SQLite serializes the conditional write claim.

    The claim, alerts, evidence and completion share one transaction. A crash
    rolls the claim back, leaving the previously committed pending/failed row.
    """
    try:
        claimed = db.session.execute(update(DetectionEvaluation).where(
            DetectionEvaluation.event_id == event_id,
            DetectionEvaluation.state.in_(("pending", "failed")),
        ).values(attempts=DetectionEvaluation.attempts + 1, updated_at=utc_now())
          .execution_options(synchronize_session=False))
        if not claimed.rowcount:
            db.session.rollback()
            return "skipped", 0
        from .engine import evaluate
        event = db.session.get(AuditEvent, event_id)
        if event is None:
            raise ValueError("Missing audit event")
        created = evaluate(event)
        db.session.execute(update(DetectionEvaluation).where(
            DetectionEvaluation.event_id == event_id).values(state="completed", updated_at=utc_now())
            .execution_options(synchronize_session=False))
        db.session.commit()
        return "completed", created
    except Exception:
        db.session.rollback()
        # Never persist exception text: it can contain SQL parameters or paths.
        current_app.logger.error("Detection evaluation failed; audit retained. Recovery required.")
        try:
            db.session.execute(update(DetectionEvaluation).where(
                DetectionEvaluation.event_id == event_id,
                DetectionEvaluation.state.in_(("pending", "failed")),
            ).values(state="failed", attempts=DetectionEvaluation.attempts + 1, updated_at=utc_now())
              .execution_options(synchronize_session=False))
            db.session.commit()
        except Exception:
            db.session.rollback()
            # The original pending/failed item remains durable for a later retry.
            current_app.logger.error("Detection failure status could not be saved; pending work retained.")
        return "failed", 0
