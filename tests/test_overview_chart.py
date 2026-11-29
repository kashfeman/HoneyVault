"""Overview activity reflects real, UTC-bucketed audit data."""
from datetime import UTC, datetime, timedelta

import pytest
from test_documents import (
    library as library,  # pytest fixture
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


def test_empty_activity_has_no_fabricated_chart(library, monkeypatch):
    monkeypatch.setattr('app.detection.views.utc_now', lambda: NOW)
    page = login(library, 'admin').get('/dashboard')
    assert 'No document activity recorded in the last 24 UTC clock hours.' in page.text
    assert 'class="activity-chart"' not in page.text


def test_boundaries_midnight_current_time_and_action_filter(library, monkeypatch):
    now = datetime(2026, 1, 2, 0, 30, tzinfo=UTC)
    start = datetime(2026, 1, 1, 1, tzinfo=UTC)
    monkeypatch.setattr('app.detection.views.utc_now', lambda: now)
    events = [
        (start - timedelta(microseconds=1), 'document.list', 'success'),
        (start, 'document.list', 'success'),
        (start + timedelta(hours=4) - timedelta(microseconds=1), 'document.preview', 'denied'),
        (start + timedelta(hours=4), 'document.download', 'error'),
        (now, 'document.preview', 'success'),
        (now + timedelta(microseconds=1), 'document.preview', 'success'),
        (now, 'alert.review', 'success'),
    ]
    with library.app_context():
        for occurred, action, outcome in events:
            db.session.add(AuditEvent(occurred_at=occurred, action=action, outcome=outcome))
        db.session.commit()
    page = login(library, 'admin').get('/dashboard')
    assert page.status_code == 200
    assert '01 Jan 2026, 6:00 AM PKT until (excluding) 01 Jan 2026, 10:00 AM PKT: 2 outcomes' in page.text
    assert '01 Jan 2026, 10:00 AM PKT until (excluding) 01 Jan 2026, 2:00 PM PKT: 1 outcome' in page.text
    assert '02 Jan 2026, 2:00 AM PKT through 02 Jan 2026, 5:30 AM PKT, so far: 1 outcome' in page.text
    assert page.text.count('class="activity-track"') == 6
    assert page.text.count(': 0 outcomes') >= 3


def test_926_pm_pakistan_event_belongs_to_6_pm_interval(library, monkeypatch):
    now = datetime(2026, 11, 16, 16, 26, tzinfo=UTC)
    monkeypatch.setattr('app.detection.views.utc_now', lambda: now)
    with library.app_context():
        db.session.add(AuditEvent(occurred_at=now, action='document.preview', outcome='success'))
        db.session.commit()
    page = login(library, 'admin').get('/dashboard')
    assert 'Latest interval: 18:00–Now (through 16 Nov 2026, 9:26 PM PKT)' in page.text
    assert '16 Nov 2026, 6:00 PM PKT' in page.text
    assert '1 <span>outcome</span>' in page.text
