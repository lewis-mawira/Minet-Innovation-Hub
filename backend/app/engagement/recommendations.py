"""Hybrid, explainable course recommender.

Score for each published course the employee has not completed:

    score =  w.similarity    * overlap of category/tags with the employee's own courses
           + w.interest      * overlap with interests the employee chose
           + w.growth        * related to an assessment they found hard (refresher)
           + w.collaborative * co-learners / (co-learners + 3)   [only at/above threshold]
           + w.popularity    * recent distinct learners, normalised   [only at/above threshold]
           + w.recency       * newly published
           + w.short_format  * short course, for employees who leave long lessons unfinished
           - w.fatigue       * shown many times and never clicked

Weights live in settings ("recommendations.weights"). Every item carries the reason of
its strongest signal. Collaborative and popularity statements are only made at or above a
configurable minimum number of *other* employees (privacy + honesty); below it the item
falls back to neutral wording. Dismissed items are hidden for `dismiss_days`.

The function `build()` is the only entry point the API uses, so a learned model can
replace the scorer later without touching the frontend.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..engagement_models import RecommendationEvent, UserPreferences
from ..lms_models import (Assessment, AssessmentAttempt, Course, CourseModule, Enrollment,
                          Lesson, LessonProgress)
from ..lms_serializers import course_card

SECTION_TITLES = {
    "continue": "Continue learning",
    "people_also_learned": "People also learned",
    "picked_for_you": "Picked for you",
    "growth": "Recommended for your growth",
    "popular": "Popular in Minet",
    "explore": "Explore something new",
}


def _terms(course: Course) -> set[str]:
    terms = {t.strip().lower() for t in (course.tags or []) if isinstance(t, str) and t.strip()}
    if course.category:
        terms.add(course.category.strip().lower())
    return terms


def _lesson_counts(db: Session, ids: list[int]) -> dict[int, int]:
    return dict(db.execute(
        select(CourseModule.course_id, func.count(Lesson.id))
        .join(Lesson, Lesson.module_id == CourseModule.id)
        .where(CourseModule.course_id.in_(ids or [-1]), Lesson.is_published.is_(True))
        .group_by(CourseModule.course_id)).all())


def _next_lesson(db: Session, enrollment: Enrollment) -> Lesson | None:
    done = set(db.scalars(select(LessonProgress.lesson_id).where(
        LessonProgress.enrollment_id == enrollment.id, LessonProgress.status == "completed")))
    for lesson in db.scalars(
            select(Lesson).join(CourseModule, CourseModule.id == Lesson.module_id)
            .where(CourseModule.course_id == enrollment.course_id, Lesson.is_published.is_(True))
            .order_by(CourseModule.position, Lesson.position)):
        if lesson.id not in done:
            return lesson
    return None


def build(db: Session, user_id: int, prefs: UserPreferences, cfg: dict,
          now: datetime | None = None) -> dict:
    now = now or datetime.now()
    rc = cfg["recommendations"]
    w = rc["weights"]
    courses = {c.id: c for c in db.scalars(select(Course).where(Course.status == "published"))}
    if not courses:
        return {"next_step": None, "sections": [], "has_activity": False}

    all_enrolments = list(db.execute(
        select(Enrollment.user_id, Enrollment.course_id, Enrollment.status,
               Enrollment.enrolled_at).where(Enrollment.course_id.in_(list(courses)))))
    mine = {e.course_id: e for e in db.scalars(
        select(Enrollment).where(Enrollment.user_id == user_id,
                                 Enrollment.course_id.in_(list(courses))))}

    # --- employee profile ---------------------------------------------------
    profile: Counter = Counter()
    for cid, e in mine.items():
        for t in _terms(courses[cid]):
            profile[t] += 1.0 if e.status == "completed" else 0.6
    interests = {i.strip().lower() for i in (prefs.interests or []) if isinstance(i, str)}

    failed_course_ids: set[int] = set()
    attempts = db.execute(
        select(Assessment.course_id, AssessmentAttempt.passed)
        .join(Assessment, Assessment.id == AssessmentAttempt.assessment_id)
        .where(AssessmentAttempt.user_id == user_id, AssessmentAttempt.submitted_at.is_not(None)))
    passed_any: dict[int, bool] = defaultdict(bool)
    for course_id, passed in attempts:
        passed_any[course_id] |= bool(passed)
        if not passed:
            failed_course_ids.add(course_id)
    struggle_terms = set().union(*[_terms(courses[c]) for c in failed_course_ids
                                   if c in courses and not passed_any[c]] or [set()])

    long_abandoned = db.scalar(
        select(func.count(LessonProgress.id))
        .join(Enrollment, Enrollment.id == LessonProgress.enrollment_id)
        .join(Lesson, Lesson.id == LessonProgress.lesson_id)
        .where(Enrollment.user_id == user_id, LessonProgress.status != "completed",
               LessonProgress.started_at.is_not(None),
               LessonProgress.started_at < now - timedelta(days=2),
               Lesson.estimated_minutes >= 15)) or 0
    prefers_short = long_abandoned >= 2

    # --- collaborative signal: other employees who completed what I completed ----
    learners: dict[int, set[int]] = defaultdict(set)      # course -> users who engaged
    completers: dict[int, set[int]] = defaultdict(set)    # course -> users who completed
    recent_learners: dict[int, set[int]] = defaultdict(set)
    window = now - timedelta(days=rc["popular_window_days"])
    for uid, cid, status, enrolled_at in all_enrolments:
        if uid == user_id:
            continue
        learners[cid].add(uid)
        if status == "completed":
            completers[cid].add(uid)
        if enrolled_at and enrolled_at >= window:
            recent_learners[cid].add(uid)
    my_anchor = [cid for cid, e in mine.items() if e.status == "completed"] or list(mine)
    collab: dict[int, tuple[int, int]] = {}                # course -> (co-learners, anchor)
    for anchor in my_anchor:
        for cid in courses:
            if cid == anchor:
                continue
            together = len(completers[anchor] & learners[cid]) if mine.get(anchor) and \
                mine[anchor].status == "completed" else len(learners[anchor] & learners[cid])
            if together >= rc["min_co_learners"] and together > collab.get(cid, (0, 0))[0]:
                collab[cid] = (together, anchor)

    # --- feedback ------------------------------------------------------------
    feedback = db.execute(
        select(RecommendationEvent.item_id, RecommendationEvent.event,
               func.count(RecommendationEvent.id), func.max(RecommendationEvent.created_at))
        .where(RecommendationEvent.user_id == user_id, RecommendationEvent.item_type == "course")
        .group_by(RecommendationEvent.item_id, RecommendationEvent.event)).all()
    impressions, clicks, dismissed = Counter(), Counter(), set()
    for item_id, event, count, last in feedback:
        if event == "impression":
            impressions[item_id] = count
        elif event == "click":
            clicks[item_id] = count
        elif event == "dismiss" and last and last >= now - timedelta(days=rc["dismiss_days"]):
            dismissed.add(item_id)

    counts = _lesson_counts(db, list(courses))
    max_recent = max((len(v) for v in recent_learners.values()), default=0) or 1

    def card(c: Course, reason: str, signal: str, score: float = 0.0, extra: dict | None = None):
        return {**course_card(c, enrollment=mine.get(c.id), lesson_count=counts.get(c.id, 0)),
                "reason": reason, "signal": signal, "score": round(score, 3), **(extra or {})}

    scored = []
    for cid, c in courses.items():
        enrolment = mine.get(cid)
        if cid in dismissed or (enrolment and enrolment.status in ("completed", "in_progress")):
            continue
        terms = _terms(c)
        sim = (sum(profile[t] for t in terms) / (sum(profile.values()) or 1)) if profile else 0.0
        interest = len(terms & interests) / (len(interests) or 1) if interests else 0.0
        growth = 1.0 if struggle_terms & terms else 0.0
        co, anchor = collab.get(cid, (0, None))
        collab_score = co / (co + 3) if co else 0.0
        recent = len(recent_learners[cid])
        popularity = recent / max_recent if recent >= rc["min_popular_learners"] else 0.0
        is_new = bool(c.published_at and c.published_at >= now - timedelta(days=rc["new_course_days"]))
        short = 1.0 if prefers_short and 0 < (c.estimated_minutes or 0) <= 30 else 0.0
        tired = impressions[cid] >= rc["fatigue_impressions"] and not clicks[cid]
        parts = {
            "similarity": w["similarity"] * sim, "interest": w["interest"] * interest,
            "growth": w["growth"] * growth, "collaborative": w["collaborative"] * collab_score,
            "popularity": w["popularity"] * popularity, "recency": w["recency"] * float(is_new),
            "short_format": w["short_format"] * short,
        }
        score = sum(parts.values()) - (w["fatigue"] if tired else 0.0)
        top = max(parts, key=parts.get)
        if parts[top] <= 0:
            top = "neutral"
        matched = sorted(terms & set(profile)) or sorted(terms & interests)
        reason = {
            "similarity": (f"Related to {matched[0].title()}, which you have been learning."
                           if matched else "Builds on courses you have taken."),
            "interest": f"Matches your interest in {(sorted(terms & interests) or ['this topic'])[0].title()}.",
            "growth": "A refresher on a topic from an assessment you found challenging.",
            "collaborative": (f"{co} colleagues who learned {courses[anchor].title} also learned this."
                              if anchor else "Colleagues with similar learning also took this."),
            "popularity": f"{recent} colleagues started this in the last {rc['popular_window_days']} days.",
            "recency": "Newly published.",
            "short_format": "A short course you can finish in one sitting.",
            "neutral": "Recommended for your learning journey.",
        }[top]
        scored.append((score, top, c, reason, {"terms": terms}))

    scored.sort(key=lambda s: (-s[0], -(s[2].published_at or datetime.min).timestamp()))
    per = rc["items_per_section"]
    used: set[int] = set()
    sections: list[dict] = []

    def take(key: str, items: list[dict]) -> None:
        items = [i for i in items if i["id"] not in used][:per]
        if items:
            used.update(i["id"] for i in items)
            sections.append({"key": key, "title": SECTION_TITLES[key], "items": items})

    # Continue learning + the single next step.
    in_progress = sorted((e for e in mine.values() if e.status == "in_progress"),
                         key=lambda e: e.last_accessed_at or e.enrolled_at, reverse=True)
    not_started = [e for e in mine.values() if e.status == "not_started"]
    next_step = None
    cont = []
    for e in in_progress:
        lesson = _next_lesson(db, e)
        reason = (f"You are {e.progress_percent}% through. Pick up where you left off."
                  if e.progress_percent else "Pick up where you left off.")
        cont.append(card(courses[e.course_id], reason, "continue",
                         extra={"next_lesson": {"id": lesson.id, "title": lesson.title,
                                                "estimated_minutes": lesson.estimated_minutes}
                                if lesson else None}))
        if next_step is None and lesson:
            next_step = {"course_id": e.course_id, "course_title": courses[e.course_id].title,
                         "lesson_id": lesson.id, "lesson_title": lesson.title,
                         "estimated_minutes": lesson.estimated_minutes,
                         "progress_percent": e.progress_percent}
    for e in not_started:
        cont.append(card(courses[e.course_id], "You enrolled but have not started yet.",
                         "continue"))
    take("continue", cont)

    take("people_also_learned", [card(c, r, s, sc) for sc, s, c, r, _ in scored
                                 if s == "collaborative"])
    take("picked_for_you", [card(c, r, s, sc) for sc, s, c, r, _ in scored
                            if s in ("similarity", "interest", "short_format", "neutral",
                                     "recency") and sc > -0.5])
    take("growth", [card(c, r, s, sc) for sc, s, c, r, _ in scored if s == "growth"])
    take("popular", [card(c, r, s, sc) for sc, s, c, r, _ in scored if s == "popularity"])
    explored = set(profile)
    take("explore", [card(c, f"Explore a new topic: {c.category or 'something different'}.",
                          "explore", sc) for sc, s, c, r, x in scored
                     if not (x["terms"] & explored) and profile])

    limit = rc["max_sections"] + (1 if sections and sections[0]["key"] == "continue" else 0)
    return {"next_step": next_step, "sections": sections[:limit],
            "has_activity": bool(mine), "prefers_short": prefers_short}


def top_picks(db: Session, user_id: int, prefs: UserPreferences, cfg: dict,
              limit: int = 3) -> list[dict]:
    """Best non-continue recommendations, for email bodies."""
    data = build(db, user_id, prefs, cfg)
    items = [i for s in data["sections"] if s["key"] != "continue" for i in s["items"]]
    return items[:limit]
