"""Overview activity reflects real, UTC-bucketed audit data."""
from datetime import UTC, datetime

import pytest
from test_documents import (
    library,  # noqa: F401 - pytest fixture
    login,
)

from app.extensions import db
from app.models import AuditEvent

NOW = datetime(2026, 11, 16, 12, 0, tzinfo=UTC)


@pytest.mark.parametrize('hours, expected', [([11], 1), ([10, 11, 12], 3)])
def test_one_populated_interval_uses_compact_truthful_summary(library, monkeypatch, hours, expected):
    monkeypatch.setattr('app.detection.views.utc_now', lambda: NOW)
    with library.app_context():
        for hour in hours:
            db.session.add(AuditEvent(occurred_at=NOW.replace(hour=hour), action='document.list', outcome='success'))
        db.session.commit()
    page = login(library, 'admin').get('/dashboard')
    assert page.status_code == 200
    assert 'class="activity-sparse"' in page.text and 'class="activity-chart"' not in page.text
    assert f'{expected} <span>' in page.text
    assert '16 Nov 2026, 2:00 PM PKT' in page.text
    assert '2026-11-16T09:00:00+00:00' in page.text
    assert 'No other list, preview or download outcomes in this 24-hour view.' in page.text


def test_multiple_intervals_show_proportional_counts_in_pakistan_time(library, monkeypatch):
    monkeypatch.setattr('app.detection.views.utc_now', lambda: NOW)
    with library.app_context():
        for hour in (6, 11, 12):
            db.session.add(AuditEvent(occurred_at=NOW.replace(hour=hour), action='document.preview', outcome='success'))
        db.session.commit()
    page = login(library, 'admin').get('/dashboard')
    assert page.status_code == 200
    assert 'class="activity-sparse"' not in page.text
    assert 'class="activity-chart"' in page.text
    assert page.text.count('class="activity-track"') == 6
    assert page.text.count('--activity-width: 0.0%') == 4
    assert '--activity-width: 50.0%' in page.text and '--activity-width: 100.0%' in page.text
    assert 'Interval starts 16 Nov 2026, 10:00 AM PKT' in page.text
    assert 'Interval starts 16 Nov 2026, 2:00 PM PKT' in page.text
