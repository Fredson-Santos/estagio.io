import uuid
from datetime import datetime, timezone

import pytest

from app.db.database import Base
from app.db.models import Job, Source
from estagio_shared.taxonomy import (
    JobArea,
    JobModality,
    JobStatus,
    SourceStatus,
)


def test_job_areas_exist():
    assert hasattr(JobArea, "TI_SOFTWARE")
    assert hasattr(JobArea, "DADOS")
    assert hasattr(JobArea, "DESIGN")
    assert JobArea.TI_SOFTWARE.value == "TI_SOFTWARE"


def test_job_modalities_exist():
    assert hasattr(JobModality, "REMOTE")
    assert hasattr(JobModality, "HYBRID")
    assert hasattr(JobModality, "ONSITE")
    assert JobModality.REMOTE.value == "REMOTE"


def test_job_statuses_exist():
    assert hasattr(JobStatus, "ACTIVE")
    assert hasattr(JobStatus, "CLOSED")


def test_source_statuses_exist():
    assert hasattr(SourceStatus, "ACTIVE")
    assert hasattr(SourceStatus, "INACTIVE")
    assert hasattr(SourceStatus, "ERROR")


@pytest.mark.asyncio
async def test_job_last_seen_at_default(db_session):
    source = Source(name="Gupy", type="json", base_url="https://gupy.io", status=SourceStatus.ACTIVE)
    db_session.add(source)
    await db_session.commit()
    job = Job(
        title="Estagio Backend",
        company="ACME",
        modality=JobModality.REMOTE,
        area=JobArea.TI_SOFTWARE,
        source_url="https://example.com/job/1",
        source_id="gupy-1",
        source_uuid=source.id,
    )
    db_session.add(job)
    await db_session.commit()
    await db_session.refresh(job)
    assert job.last_seen_at is not None


def test_removed_user_tables_not_in_metadata():
    assert "users" not in Base.metadata.tables
    assert "tracked_jobs" not in Base.metadata.tables
