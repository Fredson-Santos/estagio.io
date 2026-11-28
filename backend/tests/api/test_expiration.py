"""Testes do fluxo de expiração: /seen, /expire-stale, /active-urls e ingest com savepoint."""
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import update
from sqlalchemy.future import select

from app.db.models import Job, Source
from estagio_shared.taxonomy import JobArea, JobModality, JobStatus, SourceStatus


async def _make_job(db_session, url: str, *, last_seen_hours_ago: float | None = 0, active: bool = True) -> Job:
    source = await db_session.scalar(select(Source).where(Source.name == "Fonte"))
    if source is None:
        source = Source(name="Fonte", type="json", base_url="https://x", status=SourceStatus.ACTIVE)
        db_session.add(source)
        await db_session.flush()
    now = datetime.now(timezone.utc)
    job = Job(
        id=uuid.uuid4(),
        title="Estágio",
        company="ACME",
        modality=JobModality.ONSITE,
        area=JobArea.OUTROS,
        source_url=url,
        source_id=url,
        source_uuid=source.id,
        status=JobStatus.ACTIVE if active else JobStatus.CLOSED,
        is_active=active,
        last_seen_at=None if last_seen_hours_ago is None else now - timedelta(hours=last_seen_hours_ago),
    )
    db_session.add(job)
    await db_session.commit()
    if last_seen_hours_ago is None:
        # None explícito cai no default utcnow; força NULL como em linhas legadas
        await db_session.execute(update(Job).where(Job.id == job.id).values(last_seen_at=None))
        await db_session.commit()
    return job


async def _reload(db_session, job_id) -> Job:
    db_session.expire_all()
    return await db_session.scalar(select(Job).where(Job.id == job_id))


# --- /seen -----------------------------------------------------------------

async def test_seen_requires_admin(client):
    assert (await client.post("/api/v1/seen", json={"urls": []})).status_code == 401


async def test_seen_updates_last_seen_of_active_jobs(client, admin_headers, db_session):
    old = await _make_job(db_session, "https://app.ciadeestagios.com.br/vagas/1", last_seen_hours_ago=500)
    closed = await _make_job(db_session, "https://app.ciadeestagios.com.br/vagas/2", last_seen_hours_ago=500, active=False)

    resp = await client.post(
        "/api/v1/seen",
        json={"urls": [old.source_url, closed.source_url, "https://nao-existe/1", old.source_url]},
        headers=admin_headers,
    )
    assert resp.status_code == 200
    assert resp.json() == {"updated": 1}

    refreshed = await _reload(db_session, old.id)
    assert refreshed.last_seen_at.replace(tzinfo=timezone.utc) > datetime.now(timezone.utc) - timedelta(minutes=1)


async def test_seen_empty_list(client, admin_headers):
    resp = await client.post("/api/v1/seen", json={"urls": []}, headers=admin_headers)
    assert resp.json() == {"updated": 0}


# --- /expire-stale ----------------------------------------------------------

async def test_expire_stale_closes_only_stale_jobs_of_host(client, admin_headers, db_session):
    stale = await _make_job(db_session, "https://app.ciadeestagios.com.br/vagas/1", last_seen_hours_ago=100)
    never_seen = await _make_job(db_session, "https://ciadeestagios.com.br/vaga/2", last_seen_hours_ago=None)
    fresh = await _make_job(db_session, "https://app.ciadeestagios.com.br/vagas/3", last_seen_hours_ago=1)
    other_host = await _make_job(db_session, "https://acme.gupy.io/job/4", last_seen_hours_ago=100)
    lookalike = await _make_job(db_session, "https://falsociadeestagios.com.br/vagas/5", last_seen_hours_ago=100)

    resp = await client.post(
        "/api/v1/expire-stale",
        json={"host": "ciadeestagios.com.br", "older_than_hours": 72},
        headers=admin_headers,
    )
    assert resp.status_code == 200
    assert resp.json() == {"expired": 2}

    cases = [
        (stale, False), (never_seen, False), (fresh, True), (other_host, True), (lookalike, True),
    ]
    cases = [(job.id, job.source_url, expected) for job, expected in cases]
    for job_id, url, expected_active in cases:
        reloaded = await _reload(db_session, job_id)
        assert reloaded.is_active is expected_active, url
        if not expected_active:
            assert reloaded.status == JobStatus.CLOSED
            assert reloaded.closed_at is not None


async def test_expire_stale_rejects_short_window(client, admin_headers):
    resp = await client.post(
        "/api/v1/expire-stale", json={"host": "ciadeestagios.com.br", "older_than_hours": 1}, headers=admin_headers
    )
    assert resp.status_code == 422


async def test_expire_stale_rejects_invalid_host(client, admin_headers):
    for host in ["", "%", "ciade%", "localhost", "a b.com"]:
        resp = await client.post("/api/v1/expire-stale", json={"host": host}, headers=admin_headers)
        assert resp.status_code == 422, host


async def test_expire_stale_requires_admin(client):
    resp = await client.post("/api/v1/expire-stale", json={"host": "ciadeestagios.com.br"})
    assert resp.status_code == 401


# --- /active-urls -----------------------------------------------------------

async def test_active_urls_lists_only_active(client, admin_headers, db_session):
    active = await _make_job(db_session, "https://acme.gupy.io/job/1")
    await _make_job(db_session, "https://acme.gupy.io/job/2", active=False)

    resp = await client.get("/api/v1/active-urls", headers=admin_headers)
    assert resp.status_code == 200
    assert resp.json() == [active.source_url]


async def test_active_urls_requires_admin(client):
    assert (await client.get("/api/v1/active-urls")).status_code == 401


# --- ingest -----------------------------------------------------------------

def _item(url: str) -> dict:
    return {
        "title": "Estágio",
        "company": "ACME",
        "modality": "ONSITE",
        "area": "OUTROS",
        "source_url": url,
        "source_id": url,
        "source_name": "Gupy",
    }


async def test_ingest_integrity_error_keeps_rest_of_batch(client, admin_headers, db_session, seed_job, monkeypatch):
    """Duplicata que escapa do pré-check (corrida) não pode desfazer as outras vagas do lote."""
    async def no_existing(_session, _urls):
        return set()

    monkeypatch.setattr("app.api.v1.endpoints.ingest.find_existing_urls", no_existing)
    seed_url = seed_job.source_url

    resp = await client.post(
        "/api/v1/ingest",
        json={"items": [_item("https://x/a"), _item(seed_url), _item("https://x/b")]},
        headers=admin_headers,
    )
    assert resp.status_code == 200
    assert resp.json() == {"inserted": 2, "duplicated": 1, "errors": []}

    db_session.expire_all()
    urls = set((await db_session.execute(select(Job.source_url))).scalars().all())
    assert {"https://x/a", "https://x/b", seed_url} <= urls


async def test_ingest_sets_last_seen_at(client, admin_headers, db_session):
    await client.post("/api/v1/ingest", json={"items": [_item("https://x/new")]}, headers=admin_headers)
    job = await db_session.scalar(select(Job).where(Job.source_url == "https://x/new"))
    assert job.last_seen_at is not None


# --- source_name e delete -----------------------------------------------------

async def test_job_response_includes_source_name(client, seed_job):
    resp = await client.get(f"/api/v1/jobs/{seed_job.id}")
    assert resp.json()["source_name"] == "Gupy"

    listing = await client.get("/api/v1/jobs")
    assert listing.json()["items"][0]["source_name"] == "Gupy"


async def test_delete_job_marks_closed(client, admin_headers, seed_job, db_session):
    resp = await client.delete(f"/api/v1/jobs/{seed_job.id}", headers=admin_headers)
    assert resp.status_code == 204
    job = await _reload(db_session, seed_job.id)
    assert job.is_active is False
    assert job.status == JobStatus.CLOSED
    assert job.closed_at is not None
