"""LIVE tests: these need a running OpenMAIC and are skipped otherwise.

Everything here is still UNVERIFIED against a real instance. Run them against an
OpenMAIC started with OWNER_SINGLE_USER=true, ACCESS_CODE unset, on a private
network. They spend AI credits only in `test_live_generation`, which is opt-in.

    set OPENMAIC_LIVE_URL=http://localhost:3000
    pytest tests/test_live_openmaic.py -q
    set OPENMAIC_LIVE_GENERATE=1       (opt in to one real, billable generation)
"""
from __future__ import annotations

import os

import pytest

from app.integrations.openmaic import OpenMAICClient

LIVE_URL = os.getenv("OPENMAIC_LIVE_URL")
live = pytest.mark.skipif(not LIVE_URL, reason="set OPENMAIC_LIVE_URL to run live tests")


def _client() -> OpenMAICClient:
    return OpenMAICClient(base_url=LIVE_URL, cookie="", access_code="")


@live
def test_live_health_route_responds():
    assert _client().health()["reachable"] is True


def _known_stage_id() -> str:
    """A classroom this OpenMAIC generated for Minet: OPENMAIC_LIVE_STAGE_ID, else the
    newest one recorded on a Minet job. (The list route GET /api/persistence/documents
    requires authorization even in single-user mode -- verified live -- and Minet never
    uses it, so these tests do not either.)"""
    stage_id = os.getenv("OPENMAIC_LIVE_STAGE_ID")
    if stage_id:
        return stage_id
    from sqlalchemy import select
    from app.db import SessionLocal
    from app.lms_models import GenerationJob
    with SessionLocal() as db:
        stage_id = db.scalar(select(GenerationJob.openmaic_classroom_id)
                             .where(GenerationJob.openmaic_classroom_id.is_not(None))
                             .order_by(GenerationJob.id.desc()).limit(1))
    if not stage_id:
        pytest.skip("No generated classroom known yet; run one generation first.")
    return stage_id


@live
def test_live_single_document_read_works_with_no_cookie_in_single_user_mode():
    """Settles: the document route Minet uses needs no cookie in single-user mode."""
    document = _client().fetch_classroom_document(_known_stage_id())
    assert isinstance(document.get("scenes"), list)


@live
def test_live_an_existing_document_matches_the_shape_the_mapper_expects():
    from app.importer.maic import extract_document
    from app.importer.report import ImportReport
    document = _client().fetch_classroom_document(_known_stage_id())
    extract_document(document, ImportReport())      # must not raise MaicFormatError


@live
def test_live_every_asset_in_a_document_is_downloadable():
    from app.importer.maic import extract_document
    from app.importer.report import ImportReport
    client = _client()
    course = extract_document(client.fetch_classroom_document(_known_stage_id()), ImportReport())
    refs = {b.media_ref for s in course.scenes for b in s.blocks
            if b.media_ref and b.media_ref.startswith("ast_")}
    for ref in refs:
        payload, _ = client.fetch_asset(ref)
        assert payload


@live
@pytest.mark.skipif(not os.getenv("OPENMAIC_LIVE_GENERATE"),
                    reason="spends AI credits; set OPENMAIC_LIVE_GENERATE=1 to opt in")
def test_live_generation_end_to_end():
    client = _client()
    job = client.start_generation(requirement="A two-slide primer on insurance claims triage.")
    assert job.job_id
