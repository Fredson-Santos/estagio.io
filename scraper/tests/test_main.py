import httpx
from datetime import datetime, timedelta, timezone
import uuid
import pytest
from unittest.mock import patch, AsyncMock
from fastapi.testclient import TestClient

from src.main import create_app, _cleanup_job, _check_expired_job
from src.db.models import ScrapedJob, Source
from estagio_shared.taxonomy import JobArea, JobModality, SourceStatus


@pytest.fixture
def client(monkeypatch):
    from src.config import settings
    monkeypatch.setattr(settings, "BACKEND_API_KEY", "secret-key")
    app = create_app()
    return TestClient(app)


def test_run_endpoint_requires_auth(client):
    response = client.post("/run")
    assert response.status_code == 401


def test_run_endpoint_accepts_valid_key(client):
    with patch("src.main._etl_job", new_callable=AsyncMock):
        response = client.post("/run", headers={"X-Admin-Key": "secret-key"})
    assert response.status_code == 202
    assert response.json()["status"] == "triggered"


def test_run_endpoint_rejects_wrong_key(client):
    response = client.post("/run", headers={"X-Admin-Key": "wrong-key"})
    assert response.status_code == 401


def test_run_endpoint_when_key_empty_returns_503(monkeypatch):
    from src.config import settings
    monkeypatch.setattr(settings, "BACKEND_API_KEY", "")
    app = create_app()
    client = TestClient(app)
    response = client.post("/run", headers={"X-Admin-Key": "any-key"})
    assert response.status_code == 503
    assert response.json()["detail"] == "BACKEND_API_KEY não configurada"


@pytest.mark.asyncio
async def test_cleanup_job_deletes_old_synced(tmp_path, monkeypatch):
    from src.config import settings
    db_file = tmp_path / "scraper_main_test.db"
    monkeypatch.setattr(settings, "SCRAPER_DB_PATH", str(db_file))

    from src.db.database import engine, Base, AsyncSessionLocal
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as session:
        source = Source(name="Test", type="json", base_url="https://test.io", status=SourceStatus.ACTIVE)
        session.add(source)
        await session.commit()

        now = datetime.now(timezone.utc)
        old_date = now - timedelta(days=35)

        # 1. Antiga + synced (deve ser deletada)
        j1 = ScrapedJob(
            id=uuid.uuid4(), title="J1", company="C", modality=JobModality.REMOTE,
            area=JobArea.TI_SOFTWARE, source_url="https://1", source_id="1",
            source_uuid=source.id, synced=True, scraped_at=old_date
        )
        # 2. Recente + synced (deve permanecer)
        j2 = ScrapedJob(
            id=uuid.uuid4(), title="J2", company="C", modality=JobModality.REMOTE,
            area=JobArea.TI_SOFTWARE, source_url="https://2", source_id="2",
            source_uuid=source.id, synced=True, scraped_at=now
        )
        # 3. Antiga + NOT synced (deve permanecer)
        j3 = ScrapedJob(
            id=uuid.uuid4(), title="J3", company="C", modality=JobModality.REMOTE,
            area=JobArea.TI_SOFTWARE, source_url="https://3", source_id="3",
            source_uuid=source.id, synced=False, scraped_at=old_date
        )
        session.add_all([j1, j2, j3])
        await session.commit()

    await _cleanup_job()

    from sqlalchemy.future import select
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(ScrapedJob))
        jobs = result.scalars().all()
        urls = [j.source_url for j in jobs]
        assert "https://1" not in urls
        assert "https://2" in urls
        assert "https://3" in urls


@pytest.mark.asyncio
async def test_check_expired_job_uses_backend_active_urls():
    """A checagem cobre as vagas ativas do backend, não só as do SQLite local."""
    active = ["https://acme.gupy.io/job/1", "https://test.io/expired"]
    with patch("src.main.fetch_active_urls", return_value=active) as mock_fetch,          patch("src.main.check_expired_urls", return_value=["https://test.io/expired"]) as mock_check,          patch("src.main.sync_expirations", return_value={"expired": 1}) as mock_sync:
        await _check_expired_job()

    mock_fetch.assert_called_once()
    mock_check.assert_called_once_with(active)
    assert mock_sync.call_args.args[2] == ["https://test.io/expired"]


@pytest.mark.asyncio
async def test_check_expired_job_skips_when_no_active_urls():
    with patch("src.main.fetch_active_urls", return_value=[]),          patch("src.main.check_expired_urls") as mock_check:
        await _check_expired_job()
    mock_check.assert_not_called()


@pytest.mark.asyncio
async def test_check_expired_job_survives_backend_error():
    with patch("src.main.fetch_active_urls", side_effect=httpx.ConnectError("down")),          patch("src.main.sync_expirations") as mock_sync:
        await _check_expired_job()
    mock_sync.assert_not_called()


@pytest.mark.asyncio
async def test_etl_job_runs_sync_and_reconcile_once():
    from src.main import _etl_job
    from src.services.etl import PipelineResult

    result = PipelineResult(totals={"Cia de Estágios": 1}, seen_urls={"Cia de Estágios": ["https://u"]})
    with patch("src.main.run_pipeline", return_value=result),          patch("src.main.sync_to_backend", return_value={}) as mock_sync,          patch("src.main.report_seen_and_reconcile", return_value={}) as mock_rec:
        await _etl_job()

    mock_sync.assert_called_once()
    mock_rec.assert_called_once()
    assert mock_rec.call_args.args[2] == result.seen_urls


@pytest.mark.asyncio
async def test_etl_job_skips_when_already_running():
    from src import main as m

    await m._etl_lock.acquire()
    try:
        with patch("src.main.run_pipeline") as mock_run:
            await m._etl_job()
        mock_run.assert_not_called()
    finally:
        m._etl_lock.release()


def test_stats_endpoint_requires_auth(client):
    assert client.get("/stats").status_code == 401


@pytest.mark.asyncio
async def test_stats_endpoint_lists_recent_runs(tmp_path, monkeypatch):
    from src.config import settings
    monkeypatch.setattr(settings, "BACKEND_API_KEY", "secret-key")
    from src.db.database import engine, Base, AsyncSessionLocal
    from src.db.models import ScrapeRun
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    async with AsyncSessionLocal() as session:
        session.add(ScrapeRun(platform="Gupy", raw=1555, valid=1537, new=12, complete=True, seconds=95.0))
        await session.commit()

    response = TestClient(create_app()).get("/stats", headers={"X-Admin-Key": "secret-key"})
    assert response.status_code == 200
    row = response.json()[0]
    assert (row["platform"], row["raw"], row["valid"], row["new"], row["complete"]) == ("Gupy", 1555, 1537, 12, True)
