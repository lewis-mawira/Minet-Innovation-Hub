"""Learning streaks, weekly goals and the activity calendar, in the employee's time zone.

A learning day is a local calendar day with at least one *qualifying* event (configurable;
by default completing a lesson, passing an assessment or completing a course). A streak is
the run of consecutive learning days ending today, or ending yesterday while today is still
open ("at risk" -- shown as an invitation, never as a penalty).

Optional streak protection bridges at most N missed days per calendar week. Bridged days
are reported as `protected`, never as learning days, so activity statistics stay honest.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..engagement_models import ActivityEvent, UserPreferences
from . import clock


def _run(days: set[date], end: date, protection: int) -> tuple[int, list[date]]:
    """Length of the run of learning days ending at `end`, plus the bridged days."""
    length, protected, day = 0, [], end
    used: dict[date, int] = {}
    while True:
        if day in days:
            length += 1
        elif protection:
            week = clock.week_start(day)
            if used.get(week, 0) < protection and (day - timedelta(days=1)) in days and length:
                used[week] = used.get(week, 0) + 1
                protected.append(day)
            else:
                break
        else:
            break
        day -= timedelta(days=1)
    return length, protected


def _longest(days: set[date], protection: int) -> int:
    best = 0
    for day in days:
        if (day + timedelta(days=1)) not in days:     # only measure from run ends
            best = max(best, _run(days, day, protection)[0])
    return best


def summary(db: Session, user_id: int, prefs: UserPreferences, cfg: dict,
            now: datetime | None = None) -> dict:
    now = now or datetime.now()
    tz = prefs.timezone
    today = clock.local_date(now, tz)
    qualifying = set(cfg["streaks"]["qualifying"])
    protection = int(cfg["streaks"].get("protection_days_per_week") or 0)

    events = list(db.scalars(select(ActivityEvent).where(ActivityEvent.user_id == user_id)))
    learning = [e for e in events if e.kind in qualifying]
    days = {clock.local_date(e.occurred_at, tz) for e in learning}

    if today in days:
        current, protected = _run(days, today, protection)
        state = "active_today"
    elif (today - timedelta(days=1)) in days:
        current, protected = _run(days, today - timedelta(days=1), protection)
        state = "at_risk"
    else:
        current, protected, state = 0, [], "none"
    longest = max(_longest(days, protection), current)
    last_day = max(days) if days else None

    week0 = clock.week_start(today)
    week_days = [week0 + timedelta(days=i) for i in range(7)]
    in_week = [e for e in events if week0 <= clock.local_date(e.occurred_at, tz) <= today]
    week_learning_days = len({clock.local_date(e.occurred_at, tz) for e in in_week
                              if e.kind in qualifying})
    week_minutes = sum(e.minutes or 0 for e in in_week if e.kind == "lesson_completed")
    week_lessons = sum(1 for e in in_week if e.kind == "lesson_completed")
    progress = {"days": week_learning_days, "minutes": week_minutes,
                "lessons": week_lessons}[prefs.goal_type]

    milestones = sorted(cfg["streaks"]["milestones"])
    next_milestone = next((m for m in milestones if m > current), None)

    if not cfg["streaks"]["enabled"]:
        headline, prompt = None, None
    elif state == "active_today":
        headline = (f"You're on a {current}-day learning streak!" if current > 1
                    else "You learned something today. That's day one of a new streak.")
        prompt = (f"{next_milestone - current} more day{'s' if next_milestone - current != 1 else ''} "
                  f"to reach a {next_milestone}-day streak." if next_milestone else
                  "Fantastic consistency.")
    elif state == "at_risk":
        headline = f"Your {current}-day streak is still going."
        prompt = "Complete one lesson today to keep it going."
    else:
        headline = "Start a learning streak today."
        prompt = "One short lesson is all it takes."

    return {
        "enabled": cfg["streaks"]["enabled"],
        "current": current, "longest": longest, "state": state,
        "total_learning_days": len(days),
        "last_learning_day": last_day.isoformat() if last_day else None,
        "days_since_learning": (today - last_day).days if last_day else None,
        "protected_days": [d.isoformat() for d in protected],
        "protection_days_per_week": protection,
        "next_milestone": next_milestone,
        "headline": headline, "prompt": prompt,
        "today": today.isoformat(),
        "week": [{"date": d.isoformat(), "weekday": d.strftime("%a"),
                  "learned": d in days, "protected": d in protected,
                  "is_today": d == today, "is_future": d > today} for d in week_days],
        "goal": {
            "type": prefs.goal_type, "target": prefs.goal_target, "progress": progress,
            "met": progress >= prefs.goal_target,
            "label": {"days": "learning days", "minutes": "minutes of learning",
                      "lessons": "lessons"}[prefs.goal_type],
        },
    }
