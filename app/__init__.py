"""Backend factory, separate from the public frontend preview."""
from pathlib import Path
import click
from flask import Flask
from .config import DevelopmentConfig, TestingConfig
from .extensions import db


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_object(DevelopmentConfig)
    app.config.update(DevelopmentConfig.environment())
    if config == "testing":
        app.config.from_object(TestingConfig)
    elif isinstance(config, dict):
        app.config.update(config)
    elif config is not None:
        app.config.from_object(config)
    from .presentation import action_label, pakistan_clock, pakistan_time, utc_iso
    app.jinja_env.filters.update(pkt=pakistan_time, pkt_clock=pakistan_clock, utc_iso=utc_iso, action_label=action_label)
    db.init_app(app)
    from . import models  # Register metadata, without creating tables or data.
    from .auth import init_auth
    from .workspaces import register_workspaces
    init_auth(app)
    from .documents.demo import init_documents
    init_documents(app)
    register_workspaces(app)
    from .audit.views import audit
    app.register_blueprint(audit)
    from .detection import init_detection
    init_detection(app)

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.cli.command("init-db")
    def init_db():
        """Create missing tables, preserving existing records."""
        if db.engine.url.database not in (None, ":memory:"):
            Path(db.engine.url.database).parent.mkdir(parents=True, exist_ok=True)
        db.create_all()
        click.echo("Database initialized; existing records preserved.")

    return app
