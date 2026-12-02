"""The activity log, derived from records the platform already keeps.

Nothing in the LMS or the idea workflow writes here directly. `sync_user` reads lesson
progress, assessment attempts, enrolments and submitted ideas and inserts any event
that is missing. Each event is unique per source row, so running it again (or from the
worker and a request at the same time) never duplicates anything. This keeps one source
of truth for learning facts and needs no changes to existing code paths.
"""
from __future__ import annotations

import secrets
from datetime import datetime
from typing import Optional

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..engagement_models import ActivityEvent, UserPreferences
from ..lms_models import AssessmentAttempt, Enrollment, Lesson, LessonProgress
from ..models import Idea
from . import settings as eng_settings


def _existing(db: Session, user_id: int) -> set[tuple[str, str, int]]:
    return {(k, t, r) for k, t, r in db.execute(
        select(ActivityEvent.kind, ActivityEvent.ref_type, ActivityEvent.ref_id)
        .where(ActivityEvent.user_id == user_id))}


def _insert(db: Session, rows: list[ActivityEvent]) -> int:
    added = 0
    for row in rows:
        try:
            with db.begin_nested():
                db.add(row)
            added += 1
        except IntegrityError:   # another process inserted it first: that is fine
            pass
    return added


def sync_user(db: Session, user_id: int) -> int:
    have = _existing(db, user_id)
    rows: list[ActivityEvent] = []

    def add(kind: str, ref_type: str, ref_id: int, when: Optional[datetime],
            minutes: int = 0, meta: dict | None = None) -> None:
        if when is None or (kind, ref_type, ref_id) in have:
            return
        have.add((kind, ref_type, ref_id))
        rows.append(ActivityEvent(user_id=user_id, kind=kind, ref_type=ref_type, ref_id=ref_id,
                                  occurred_at=when, minutes=minutes, meta=meta))

    progress = db.execute(
        select(LessonProgress, Lesson.estimated_minutes, Enrollment.course_id)
        .join(Enrollment, Enrollment.id == LessonProgress.enrollment_id)
        .join(Lesson, Lesson.id == LessonProgress.lesson_id)
        .where(Enrollment.user_id == user_id)).all()
    for row, est_minutes, course_id in progress:
        add("lesson_started", "lesson", row.lesson_id, row.started_at,
            meta={"course_id": course_id})
        if row.status == "completed":
            minutes = est_minutes or max(1, round((row.seconds_spent or 0) / 60))
            add("lesson_completed", "lesson", row.lesson_id, row.completed_at, minutes,
                meta={"course_id": course_id})

    for e in db.scalars(select(Enrollment).where(Enrollment.user_id == user_id,
                                                 Enrollment.completed_at.is_not(None))):
        add("course_completed", "course", e.course_id, e.completed_at)

    first_pass: dict[int, datetime] = {}
    for a in db.scalars(select(AssessmentAttempt).where(
            AssessmentAttempt.user_id == user_id, AssessmentAttempt.submitted_at.is_not(None))
            .order_by(AssessmentAttempt.submitted_at)):
        add("assessment_submitted", "attempt", a.id, a.submitted_at,
            meta={"assessment_id": a.assessment_id, "passed": bool(a.passed),
                  "percent": a.percent})
        if a.passed and a.assessment_id not in first_pass:
            first_pass[a.assessment_id] = a.submitted_at
    for assessment_id, when in first_pass.items():
        add("assessment_passed", "assessment", assessment_id, when)

    for idea in db.scalars(select(Idea).where(Idea.owner_id == user_id,
                                              Idea.submitted_at.is_not(None),
                                              Idea.is_illustrative.is_(False))):
        add("idea_submitted", "idea", idea.id, idea.submitted_at,
            meta={"challenge_id": idea.challenge_id})

    added = _insert(db, rows)
    db.commit()
    return added


def record(db: Session, user_id: int, kind: str, ref_type: str, ref_id: int,
           when: Optional[datetime] = None, meta: dict | None = None) -> bool:
    """Directly record an event that has no source table (e.g. viewing a challenge)."""
    added = _insert(db, [ActivityEvent(user_id=user_id, kind=kind, ref_type=ref_type,
                                       ref_id=ref_id, occurred_at=when or datetime.now(),
                                       meta=meta)])
    db.commit()
    return bool(added)


def get_prefs(db: Session, user_id: int) -> UserPreferences:
    prefs = db.get(UserPreferences, user_id)
    if prefs is None:
        goals = eng_settings.get_all(db)["goals"]
        prefs = UserPreferences(
            user_id=user_id, goal_type=goals["default_type"], goal_target=goals["default_target"],
            categories={}, interests=[], unsubscribe_token=secrets.token_urlsafe(24))
        db.add(prefs)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            prefs = db.get(UserPreferences, user_id)
    return prefs
