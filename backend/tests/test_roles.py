"""Role matrix, route protection and the Academy audit trail."""
import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.db import SessionLocal
from app.main import app
from app.models import ActivityLog
from helpers import ALEX, AMINA, PETER, admin_client, login, user_id
from test_lms import _add_lesson, _delete_course, _publish

LMS_ADMIN = "/api/lms/admin"

# The only routes that may be called without signing in.
PUBLIC = {
    ("GET", "/api/health"),
    ("POST", "/api/auth/login"),
    ("GET", "/api/lms/certificates/verify/{code}"),
}


def test_every_route_requires_sign_in_except_the_public_ones():
    anonymous = TestClient(app)
    leaks = []
    for path, methods in app.openapi()["paths"].items():
        for method in methods:
            if (method.upper(), path) in PUBLIC:
                continue
            url = re.sub(r"\{[^}]+\}", "1", path)
            r = anonymous.request(method.upper(), url, json={})
            if r.status_code != 401:
                leaks.append((method.upper(), path, r.status_code))
    assert not leaks, f"These routes answered a signed-out request: {leaks}"


def test_certificate_verification_is_public():
    r = TestClient(app).get("/api/lms/certificates/verify/NOSUCHCODE")
    assert r.status_code == 200 and r.json()["valid"] is False


def test_employee_has_no_admin_or_authoring_access():
    c = login(*ALEX)
    assert c.get("/api/admin/overview").status_code == 403
    assert c.get("/api/admin/users").status_code == 403
    assert c.get(f"{LMS_ADMIN}/courses").status_code == 403
    assert c.post(f"{LMS_ADMIN}/courses", json={"title": "Nope"}).status_code == 403
    assert c.get(f"{LMS_ADMIN}/analytics").status_code == 403
    perms = c.get("/api/auth/me").json()["permissions"]
    assert "idea:create" in perms and "course:enrol" in perms and "course:create" not in perms


def test_course_author_can_author_but_not_publish_or_see_analytics():
    c = login(*PETER)
    created = c.post(f"{LMS_ADMIN}/courses", json={"title": "Role test course (author)"})
    assert created.status_code == 201, created.text
    cid = created.json()["id"]
    try:
        assert c.post(f"{LMS_ADMIN}/courses/{cid}/publish", json={}).status_code == 403
        assert c.post(f"{LMS_ADMIN}/courses/{cid}/archive").status_code == 403
        assert c.get(f"{LMS_ADMIN}/analytics").status_code == 403
        assert c.get("/api/admin/users").status_code == 403
    finally:
        _delete_course(cid)
        with SessionLocal() as db:
            db.execute(delete(ActivityLog).where(ActivityLog.entity_type == "course", ActivityLog.entity_id == cid))
            db.commit()


def test_learning_admin_gets_analytics_but_not_user_management():
    c = login(*AMINA)
    assert c.get(f"{LMS_ADMIN}/analytics").status_code == 200
    assert c.get("/api/admin/users").status_code == 403
    assert c.get("/api/admin/activity").status_code == 403


def test_innovation_admin_has_everything():
    c = admin_client()
    assert c.get("/api/admin/users").status_code == 200
    assert c.get(f"{LMS_ADMIN}/analytics").status_code == 200
    assert c.get(f"{LMS_ADMIN}/courses").status_code == 200


def test_academy_activity_is_audited():
    admin = admin_client()
    created = admin.post(f"{LMS_ADMIN}/courses", json={"title": "Audit trail course (test)",
                                                       "summary": "Used by the automated tests."})
    assert created.status_code == 201
    cid = created.json()["id"]
    alex_id = user_id(ALEX[0])
    try:
        _, lesson_id = _add_lesson(cid)
        _publish(cid)
        alex = login(*ALEX)
        assert alex.post(f"/api/lms/courses/{cid}/enrol").status_code == 201
        done = alex.post(f"/api/lms/lessons/{lesson_id}/complete", json={})
        assert done.status_code == 200, done.text
        # Completing again must not log a second completion.
        alex.post(f"/api/lms/lessons/{lesson_id}/complete", json={})

        log = admin.get(f"/api/admin/activity?category=academy&limit=50").json()["items"]
        mine = [a["action"] for a in log if a["user"] and a["user"]["id"] == alex_id
                and a["entity_id"] in (cid, lesson_id) or a["action"] == "academy.certificate_earned"
                and a["user"] and a["user"]["id"] == alex_id]
        assert mine.count("academy.course_enrolled") == 1
        assert mine.count("academy.lesson_completed") == 1
        assert mine.count("academy.course_completed") == 1
        assert "academy.certificate_earned" in mine
        authoring = [a["action"] for a in admin.get("/api/admin/activity?category=admin&limit=50").json()["items"]]
        assert "admin.course_created" in authoring and "admin.course_published" in authoring
    finally:
        _delete_course(cid)
        with SessionLocal() as db:
            db.execute(delete(ActivityLog).where(ActivityLog.user_id == alex_id,
                                                 ActivityLog.category == "academy"))
            db.execute(delete(ActivityLog).where(ActivityLog.entity_type.in_(["course", "lesson", "certificate"]),
                                                 ActivityLog.category.in_(["admin", "academy"]),
                                                 ActivityLog.entity_id.in_([cid, lesson_id])))
            db.commit()
