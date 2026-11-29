"""Presentation-only Pakistan time and human-readable audit action labels."""
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

PAKISTAN = ZoneInfo("Asia/Karachi")
ACTIONS = {
    "document.list": "Document library opened",
    "document.preview": "Document preview requested",
    "document.download": "Document download requested",
    "document.create": "Document created",
    "document.update": "Document updated",
    "alert.review": "Alert reviewed",
    "rule.update": "Detection rule updated",
}


def aware(value):
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("A timezone-aware timestamp is required")
    return value


def pakistan_time(value):
    local = aware(value).astimezone(PAKISTAN)
    hour = local.hour % 12 or 12
    return f"{local:%d %b %Y}, {hour}:{local:%M} {'AM' if local.hour < 12 else 'PM'} {local:%Z}"


def pakistan_clock(value):
    return aware(value).astimezone(PAKISTAN).strftime("%H:%M")


def utc_iso(value):
    return aware(value).astimezone(UTC).isoformat()


def action_label(value):
    return ACTIONS.get(value, value)
