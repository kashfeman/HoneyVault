"""Detection setup is explicit and non-destructive; no rules run in the public preview."""
from datetime import datetime, timezone

import click
from sqlalchemy import inspect, select
from sqlalchemy.exc import SQLAlchemyError

from ..extensions import db
from ..models import AlertContext, AuditEvent, DetectionEvaluation, DetectionSnapshot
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

    @app.cli.command("init-detection-history")
    def init_history():
        """Add historical context tables without changing existing records."""
        try:
            schema = inspect(db.engine)
            required = ("audit_event", "alert", "detection_evaluation", "detection_rule")
            if db.engine.dialect.name != "sqlite" or not all(schema.has_table(name) for name in required):
                raise click.ClickException("An initialized SQLite recovery database is required.")
            with db.engine.begin() as connection:
                for table in (DetectionSnapshot.__table__, AlertContext.__table__):
                    table.create(connection, checkfirst=True)
            schema = inspect(db.engine)
            for table, columns, foreign_keys in (
                ("detection_snapshot", {"event_id", "context", "captured_at"}, {("event_id", "audit_event", "id")}),
                ("alert_context", {"alert_id", "event_id", "context"}, {("alert_id", "alert", "id"), ("event_id", "audit_event", "id")})):
                actual = {c["name"] for c in schema.get_columns(table)}
                fks = {(f["constrained_columns"][0], f["referred_table"], f["referred_columns"][0])
                       for f in schema.get_foreign_keys(table) if len(f["constrained_columns"]) == 1}
                if actual != columns or not foreign_keys.issubset(fks) or schema.get_pk_constraint(table)["constrained_columns"] != ["event_id" if table == "detection_snapshot" else "alert_id"]:
                    raise click.ClickException("Incompatible history table; operator review required.")
        except SQLAlchemyError:
            raise click.ClickException("History setup failed; inspect the database before retrying.") from None
        click.echo("Detection history tables are ready; existing records were not changed.")

    @app.cli.command("recover-detection")
    @click.option("--limit", type=click.IntRange(1, 1000), default=100, show_default=True)
    @click.option("--legacy-current-policy", is_flag=True, help="Explicitly evaluate legacy work lacking a snapshot under current policy.")
    def recover(limit, legacy_current_policy):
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
                use_current = legacy_current_policy and db.session.get(DetectionSnapshot, event_id) is None
                if use_current:
                    db.session.rollback()
                state, generated = process_evaluation(event_id, current_policy=True) if use_current else process_evaluation(event_id)
                counts[state] += 1
                alerts += generated
        except SQLAlchemyError:
            db.session.rollback()
            raise click.ClickException("Recovery unavailable; verify the recovery table and database.") from None
        click.echo(f"Completed {counts['completed']}; failed {counts['failed']}; skipped {counts['skipped']}; generated {alerts} alerts.")
        if counts["failed"]:
            raise click.ClickException("Some evaluations remain pending or failed; inspect logs and retry.")

    @app.cli.command("replay-detection")
    @click.option("--mode", type=click.Choice(["historical", "current"]), required=True)
    @click.option("--since", required=True, help="Inclusive UTC ISO timestamp, e.g. 2026-11-16T00:00:00Z")
    @click.option("--until", required=True, help="Exclusive UTC ISO timestamp")
    def replay(mode, since, until):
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
            missing = 0
            for identifier in identifiers:
                work = db.session.get(DetectionEvaluation, identifier)
                snapshot = db.session.get(DetectionSnapshot, identifier)
                if mode == "historical":
                    if snapshot is None or work is None:
                        missing += 1
                    elif work.state != "completed":
                        from .recovery import process_evaluation
                        db.session.rollback()
                        state, generated = process_evaluation(identifier)
                        if state == "failed":
                            raise click.ClickException("Historical replay interrupted; audit retained.")
                        count += generated
                    else:
                        count += evaluate(db.session.get(AuditEvent, identifier))
                        db.session.commit()
                else:
                    count += evaluate(db.session.get(AuditEvent, identifier), current_policy=True)
                    db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            raise click.ClickException("Replay interrupted; audit retained. Retry the same range safely.") from None
        click.echo(f"Mode {mode}; examined {len(identifiers)} outcomes; generated {count} new alerts; historical context unavailable for {missing}.")
        if missing:
            raise click.ClickException("Historical context was not recorded for some events; no context was invented.")
