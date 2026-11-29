"""Detection setup is explicit and non-destructive; no rules run in the public preview."""
from datetime import datetime, timezone

import click
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from ..extensions import db
from ..models import AuditEvent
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
                count += evaluate(db.session.get(AuditEvent, identifier))
                db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            raise click.ClickException("Replay interrupted; audit retained. Retry the same range safely.") from None
        click.echo(f"Evaluated {len(identifiers)} outcomes; generated {count} new alerts.")
