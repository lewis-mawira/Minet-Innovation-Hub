"""Engagement configuration: coded defaults, overridden per top-level key from eng_settings.

Administrators edit these through /api/engagement/admin/settings. Unknown keys are
rejected, and every value is validated by `validate()` before it is stored.
"""
from __future__ import annotations

import copy
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..engagement_models import EngagementSetting

QUALIFYING_CHOICES = ("lesson_completed", "assessment_submitted", "assessment_passed",
                      "course_completed", "idea_submitted")

DEFAULTS: dict[str, Any] = {
    "streaks": {
        "enabled": True,
        # What counts as a learning day. Opening the app never does.
        "qualifying": ["lesson_completed", "assessment_passed", "course_completed"],
        # Optional, transparent streak protection: up to N missed days per calendar week
        # are bridged and shown as "protected". 0 = off. Never changes activity counts.
        "protection_days_per_week": 0,
        "milestones": [3, 5, 7, 14, 30, 50, 100],
    },
    "goals": {
        "default_type": "days",
        "default_target": 3,
        "options": [
            {"type": "days", "target": 3}, {"type": "days", "target": 5},
            {"type": "minutes", "target": 30}, {"type": "minutes", "target": 60},
            {"type": "lessons", "target": 3},
        ],
    },
    "channels": {"in_app": True, "email": True},
    "categories": {"learning": True, "milestones": True, "recommendations": True,
                   "innovation": True},
    # Per-rule switches. Rules not listed use their coded defaults (see rules.py).
    "rules": {},
    "limits": {
        "max_learning_emails_per_day": 1,
        "max_engagement_emails_per_week": 3,
        "max_in_app_per_day": 4,
        "conversion_window_hours": 72,
    },
    "schedule": {
        "missed_day_after_days": 1,      # friendly reminder after one missed day
        "reengage_after_days": 3,        # slightly stronger reminder
        "personalised_email_after_days": 7,
        "deadline_reminder_days": 3,     # before a challenge closes
        "new_challenge_window_days": 7,
        "idea_quiet_after_days": 30,
    },
    "recommendations": {
        "min_co_learners": 3,            # privacy + honesty threshold for "people also learned"
        "min_popular_learners": 3,
        "popular_window_days": 30,
        "new_course_days": 30,
        "dismiss_days": 60,
        "fatigue_impressions": 6,        # shown this often without a click -> demoted
        "max_sections": 4,
        "items_per_section": 4,
        "weights": {
            "similarity": 3.0, "collaborative": 2.5, "interest": 2.0, "growth": 1.5,
            "popularity": 1.0, "recency": 0.8, "short_format": 1.0, "fatigue": 1.5,
        },
    },
    "ai": {"enabled": False},
    "experiments": {"enabled": False},
}


def _merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def get_all(db: Session) -> dict[str, Any]:
    rows = {r.key: r.value for r in db.scalars(select(EngagementSetting))}
    return {key: _merge(default, rows.get(key) or {}) if isinstance(default, dict)
            else rows.get(key, default) for key, default in DEFAULTS.items()}


class SettingsError(ValueError):
    pass


def validate(key: str, value: Any) -> None:
    if key not in DEFAULTS:
        raise SettingsError(f"Unknown setting: {key}")
    if not isinstance(value, dict):
        raise SettingsError(f"{key} must be an object.")
    if key == "streaks":
        bad = [q for q in value.get("qualifying", []) if q not in QUALIFYING_CHOICES]
        if bad:
            raise SettingsError(f"Not a qualifying activity: {', '.join(bad)}")
        if "qualifying" in value and not value["qualifying"]:
            raise SettingsError("At least one activity must count as learning.")
        p = value.get("protection_days_per_week", 0)
        if not isinstance(p, int) or not 0 <= p <= 2:
            raise SettingsError("Streak protection must be 0, 1 or 2 days per week.")
    if key == "limits":
        for name, number in value.items():
            if not isinstance(number, int) or number < 0 or number > 500:
                raise SettingsError(f"{name} must be a whole number between 0 and 500.")
    if key == "recommendations":
        if value.get("min_co_learners", 3) < 2:
            raise SettingsError("min_co_learners must be at least 2 to protect privacy.")
        for name, weight in (value.get("weights") or {}).items():
            if not isinstance(weight, (int, float)) or not 0 <= weight <= 10:
                raise SettingsError(f"Weight {name} must be between 0 and 10.")
    if key == "goals":
        t = value.get("default_type")
        if t is not None and t not in ("days", "minutes", "lessons"):
            raise SettingsError("default_type must be days, minutes or lessons.")


def put(db: Session, key: str, value: dict, *, user_id: int | None) -> dict:
    validate(key, value)
    row = db.get(EngagementSetting, key) or EngagementSetting(key=key)
    row.value = value
    row.updated_by_id = user_id
    db.add(row)
    db.commit()
    return get_all(db)[key]
