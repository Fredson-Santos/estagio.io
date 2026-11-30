import uuid
import pytest
import pytest_asyncio
from unittest.mock import patch, MagicMock
import httpx
from src.db.models import ScrapedJob, Source
from src.services.sync import sync_to_backend, sync_expirations
from estagio_shared.taxonomy import JobArea, JobModality, SourceStatus


@pytest_asyncio.fixture
async def setup_scraper_db(tmp_path, monkeypatch):

    from src.config import settings
    db_file = tmp_path / "scraper_test.db"
    monkeypatch.setattr(settings, "SCRAPER_DB_PATH", str(db_file))

    from src.db.database import engine, Base, AsyncSessionLocal
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as session:
        source = Source(name="Test", type="json", base_url="https://test.io", status=SourceStatus.ACTIVE)
        session.add(source)
        await session.commit()

        job = ScrapedJob(
            id=uuid.uuid4(),
            title="Estágio Python Sync",
            company="Sync Corp",
            location="São Paulo",
            modality=JobModality.REMOTE,
            area=JobArea.TI_SOFTWARE,
            description="Descrição da vaga de teste para sync",
            source_url="https://test.io/job/sync1",
            source_id="sync1",
            source_uuid=source.id,
            synced=False,
        )
        session.add(job)
        await session.commit()

    yield db_file

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest.mark.asyncio
async def test_sync_to_backend_marks_synced_on_success(setup_scraper_db):
    mock_resp = MagicMock()
    mock_resp.raise_for_status = MagicMock()
    mock_resp.json.return_value = {"inserted": 1, "duplicated": 0, "errors": []}

    with patch("httpx.AsyncClient.post", return_value=mock_resp):
        res = await sync_to_backend("http://backend:8000", "test-key")

    assert res["inserted"] == 1

    from src.db.database import AsyncSessionLocal
    from sqlalchemy.future import select
    async with AsyncSessionLocal() as session:
        job = (await session.execute(select(ScrapedJob))).scalars().first()
        assert job.synced is True


@pytest.mark.asyncio
async def test_sync_to_backend_does_not_mark_on_http_error(setup_scraper_db):
    with patch("httpx.AsyncClient.post", side_effect=httpx.HTTPError("Connection refused")):
        res = await sync_to_backend("http://backend:8000", "test-key")

    assert res["inserted"] == 0
    assert len(res["errors"]) == 1

    from src.db.database import AsyncSessionLocal
    from sqlalchemy.future import select
    async with AsyncSessionLocal() as session:
        job = (await session.execute(select(ScrapedJob))).scalars().first()
        assert job.synced is False


@pytest.mark.asyncio
async def test_sync_expirations_sends_correct_payload():
    mock_resp = MagicMock()
    mock_resp.raise_for_status = MagicMock()
    mock_resp.json.return_value = {"expired": 2}

    with patch("httpx.AsyncClient.post", return_value=mock_resp) as mock_post:
        res = await sync_expirations("http://backend:8000", "key", ["https://url1", "https://url2"])

    assert res["expired"] == 2
    mock_post.assert_called_once()
    _, kwargs = mock_post.call_args
    assert kwargs["json"] == {"expired_urls": ["https://url1", "https://url2"]}


@pytest.mark.asyncio
async def test_sync_to_backend_sends_source_name(setup_scraper_db):
    mock_resp = MagicMock()
    mock_resp.raise_for_status = MagicMock()
    mock_resp.json.return_value = {"inserted": 1, "duplicated": 0, "errors": []}

    with patch("httpx.AsyncClient.post", return_value=mock_resp) as mock_post:
        await sync_to_backend("http://backend:8000", "test-key")

    item = mock_post.call_args.kwargs["json"]["items"][0]
    assert item["source_name"] == "Test"


# --- report_seen_and_reconcile --------------------------------------------------

from src.services.sync import report_seen_and_reconcile


def _ok(payload: dict):
    r = MagicMock()
    r.raise_for_status = MagicMock()
    r.json.return_value = payload
    return r


@pytest.mark.asyncio
async def test_reconcile_reports_seen_and_expires_only_platforms_with_jobs():
    seen = {"Cia de Estágios": ["https://a", "https://b"], "Gupy": [], "Abler": ["https://a"]}
    hosts = {"Cia de Estágios": "ciadeestagios.com.br", "Gupy": "gupy.io"}

    def fake_post(url, json, headers):
        return _ok({"updated": len(json["urls"])} if url.endswith("/seen") else {"expired": 7})

    with patch("httpx.AsyncClient.post", side_effect=fake_post) as mock_post:
        summary = await report_seen_and_reconcile("http://backend:8000/", "k", seen, hosts, 72)

    calls = [(c.args[0], c.kwargs["json"]) for c in mock_post.call_args_list]
    assert calls[0] == ("http://backend:8000/api/v1/seen", {"urls": ["https://a", "https://b"]})
    expire_calls = [c for c in calls if c[0].endswith("/expire-stale")]
    # Gupy veio vazia nesta execução: nunca reconcilia
    assert expire_calls == [("http://backend:8000/api/v1/expire-stale", {"host": "ciadeestagios.com.br", "older_than_hours": 72})]
    assert summary == {"seen": 2, "expired": {"Cia de Estágios": 7}}


@pytest.mark.asyncio
async def test_reconcile_chunks_seen_urls():
    urls = [f"https://u/{i}" for i in range(2500)]
    with patch("httpx.AsyncClient.post", return_value=_ok({"updated": 1})) as mock_post:
        await report_seen_and_reconcile("http://b", "k", {"X": urls}, {}, 72)
    sizes = [len(c.kwargs["json"]["urls"]) for c in mock_post.call_args_list]
    assert sizes == [1000, 1000, 500]


@pytest.mark.asyncio
async def test_reconcile_stops_on_backend_error():
    with patch("httpx.AsyncClient.post", side_effect=httpx.ConnectError("down")) as mock_post:
        summary = await report_seen_and_reconcile(
            "http://b", "k", {"Cia de Estágios": ["https://a"]}, {"Cia de Estágios": "ciadeestagios.com.br"}, 72
        )
    assert "error" in summary
    assert mock_post.call_count == 1  # não tenta expirar depois de falhar o /seen


@pytest.mark.asyncio
async def test_sync_sends_logos_before_jobs(setup_scraper_db):
    from src.db.database import AsyncSessionLocal
    from src.db.models import CompanyLogo
    from sqlalchemy.future import select

    async with AsyncSessionLocal() as session:
        session.add(CompanyLogo(hash="a" * 32, content_type="image/png", data=b"\x89PNG\r\n\x1a\nxx"))
        await session.commit()

    mock_resp = MagicMock()
    mock_resp.raise_for_status = MagicMock()
    mock_resp.json.return_value = {"inserted": 1, "duplicated": 0, "errors": []}
    with patch("httpx.AsyncClient.post", return_value=mock_resp) as mock_post:
        await sync_to_backend("http://backend:8000", "test-key")

    urls = [call.args[0] for call in mock_post.call_args_list]
    assert urls == ["http://backend:8000/api/v1/ingest/logos", "http://backend:8000/api/v1/ingest"]
    logo_payload = mock_post.call_args_list[0].kwargs["json"]["items"][0]
    assert logo_payload["hash"] == "a" * 32
    assert logo_payload["content_type"] == "image/png"

    async with AsyncSessionLocal() as session:
        logo = (await session.execute(select(CompanyLogo))).scalars().one()
        assert logo.synced is True


@pytest.mark.asyncio
async def test_reconcile_skips_platforms_with_incomplete_collection():
    seen = {"Cia de Estágios": ["https://a"], "Abler": ["https://b"]}
    hosts = {"Cia de Estágios": "ciadeestagios.com.br", "Abler": "abler.in"}

    def fake_post(url, json, headers):
        return _ok({"updated": len(json["urls"])} if url.endswith("/seen") else {"expired": 3})

    with patch("httpx.AsyncClient.post", side_effect=fake_post) as mock_post:
        summary = await report_seen_and_reconcile(
            "http://b", "k", seen, hosts, 72, {"Cia de Estágios": True, "Abler": False}
        )
    expired_hosts = [c.kwargs["json"]["host"] for c in mock_post.call_args_list if c.args[0].endswith("/expire-stale")]
    # Abler parou no meio: fechar as vagas "sumidas" fecharia vagas abertas
    assert expired_hosts == ["ciadeestagios.com.br"]
    assert summary["expired"] == {"Cia de Estágios": 3}
