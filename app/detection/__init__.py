"""Detection setup is explicit and non-destructive; no rules run in the public preview."""
from datetime import datetime, timezone

import click
from sqlalchemy import inspect, select
from sqlalchemy.exc import SQLAlchemyError

from ..extensions import db
from ..models import AuditEvent, DetectionEvaluation
from .engine import ACCESS, evaluate, install_defaults


def init_detection(app):
    from .views import register_security
    register_security(app)

    @app.cli.command("init-detection-rules")
    def init_rules():
        """Add missing default rules only; preserve all existing records/settings."""
        try:
            count = install_defaults()
        except SQLAlchemyError:
            db.session.rollback()
            raise click.ClickException("Rule setup failed; no changes committed.") from None
        click.echo(f"Added {count} detection rules; existing settings preserved.")

    @app.cli.command("init-detection-recovery")
    def init_recovery():
        """Add the detection work table to an existing initialized SQLite database."""
        try:
            if db.engine.dialect.name != "sqlite" or not inspect(db.engine).has_table("audit_event"):
                raise click.ClickException("An initialized SQLite database is required; no changes made.")
            with db.engine.begin() as connection:
                DetectionEvaluation.__table__.create(connection, checkfirst=True)
            schema = inspect(db.engine)
            columns = {col["name"]: col for col in schema.get_columns("detection_evaluation")}
            foreign_keys = schema.get_foreign_keys("detection_evaluation")
            checks = {item["name"] for item in schema.get_check_constraints("detection_evaluation")}
            if (set(columns) != {"event_id", "state", "attempts", "updated_at"}
                    or any(columns[name]["nullable"] for name in columns)
                    or schema.get_pk_constraint("detection_evaluation")["constrained_columns"] != ["event_id"]
                    or not any(fk["constrained_columns"] == ["event_id"] and fk["referred_table"] == "audit_event"
                               and fk["referred_columns"] == ["id"] for fk in foreign_keys)
                    or not {"valid_evaluation_state", "valid_evaluation_attempts"}.issubset(checks)):
                raise click.ClickException("Existing recovery table has an incompatible schema; operator review required.")
        except SQLAlchemyError:
            raise click.ClickException("Recovery setup failed; inspect the database before retrying.") from None
        click.echo("Detection recovery table is ready; existing records were not changed.")

    @app.cli.command("recover-detection")
    @click.option("--limit", type=click.IntRange(1, 1000), default=100, show_default=True)
    def recover(limit):
        """Attempt one bounded batch of pending and failed evaluations."""
        from .recovery import process_evaluation
        try:
            ids = db.session.scalars(select(DetectionEvaluation.event_id).join(
                AuditEvent, AuditEvent.id == DetectionEvaluation.event_id).where(
                DetectionEvaluation.state.in_(("pending", "failed")))
                .order_by(AuditEvent.occurred_at, AuditEvent.id).limit(limit)).all()
            # End the read transaction before acquiring a SQLite write lock.
            db.session.rollback()
            counts = {"completed": 0, "failed": 0, "skipped": 0}
            alerts = 0
            for event_id in ids:
                state, generated = process_evaluation(event_id)
                counts[state] += 1
                alerts += generated
        except SQLAlchemyError:
            db.session.rollback()
            raise click.ClickException("Recovery unavailable; verify the recovery table and database.") from None
        click.echo(f"Completed {counts['completed']}; failed {counts['failed']}; skipped {counts['skipped']}; generated {alerts} alerts.")
        if counts["failed"]:
            raise click.ClickException("Some evaluations remain pending or failed; inspect logs and retry.")

    @app.cli.command("replay-detection")
    @click.option("--since", required=True, help="Inclusive UTC ISO timestamp, e.g. 2026-11-16T00:00:00Z")
    @click.option("--until", required=True, help="Exclusive UTC ISO timestamp")
    def replay(since, until):
        """Retry up to 10000 genuine document outcomes in an explicit UTC range."""
        try:
            bounds = [datetime.fromisoformat(v.replace("Z", "+00:00")) for v in (since, until)]
            if any(v.tzinfo is None or v.utcoffset().total_seconds() != 0 for v in bounds) or bounds[0] >= bounds[1]:
                raise ValueError
        except ValueError:
            raise click.ClickException("Use an increasing pair of timezone-aware UTC timestamps.") from None
        try:
            identifiers = db.session.scalars(select(AuditEvent.id).where(
                AuditEvent.action.in_(ACCESS), AuditEvent.rule_id.is_(None),
                AuditEvent.occurred_at >= bounds[0], AuditEvent.occurred_at < bounds[1])
                .order_by(AuditEvent.occurred_at, AuditEvent.id).limit(10001)).all()
            if len(identifiers) > 10000:
                raise click.ClickException("More than 10000 outcomes; narrow the UTC range.")
            count = 0
            for identifier in identifiers:
                work = db.session.get(DetectionEvaluation, identifier)
                if work is not None and work.state != "completed":
                    from .recovery import process_evaluation
                    db.session.rollback()
                    state, generated = process_evaluation(identifier)
                    if state == "failed":
                        raise click.ClickException("Replay interrupted; audit retained. Retry the same range safely.")
                    count += generated
                else:
                    count += evaluate(db.session.get(AuditEvent, identifier))
                    db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            raise click.ClickException("Replay interrupted; audit retained. Retry the same range safely.") from None
        click.echo(f"Evaluated {len(identifiers)} outcomes; generated {count} new alerts.")
