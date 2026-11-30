"""Logos baixados na coleta (Abler: link S3 assinado que expira em 15 min)."""
import base64
from unittest.mock import patch

import httpx
import pytest
from sqlalchemy.future import select

from src.services.logos import MAX_LOGO_BYTES, download_logo, make_logo
from tests.test_etl import _job, _run, scraper_db  # noqa: F401 (fixture)

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)


def _client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def test_make_logo_identifies_real_type_and_rejects_svg():
    logo = make_logo(PNG)
    assert logo.content_type == "image/png"
    assert logo.path == f"/logos/{logo.hash}.png"
    assert len(logo.hash) == 32
    assert make_logo(b'<svg xmlns="http://www.w3.org/2000/svg"></svg>') is None
    assert make_logo(b"") is None


@pytest.mark.asyncio
async def test_download_logo_ok_and_failures():
    async with _client(lambda req: httpx.Response(200, content=PNG)) as client:
        assert (await download_logo(client, "https://bucket/logo.png?X-Amz-Expires=900")).data == PNG
        assert await download_logo(client, None) is None
        assert await download_logo(client, "ftp://x/logo.png") is None

    async with _client(lambda req: httpx.Response(403)) as client:
        assert await download_logo(client, "https://bucket/expirado.png") is None

    big = PNG + b"\0" * MAX_LOGO_BYTES
    async with _client(lambda req: httpx.Response(200, content=big)) as client:
        assert await download_logo(client, "https://bucket/grande.png") is None

    def boom(req):
        raise httpx.ConnectError("sem rede")
    async with _client(boom) as client:
        assert await download_logo(client, "https://bucket/logo.png") is None


@pytest.mark.asyncio
async def test_abler_scraper_saves_logo_and_uses_hosted_path():
    from src.scrapers import abler

    raw = [
        {"id": 1, "attributes": {"title": "Estágio Comercial", "company": "SolMiranda", "city": "Salvador", "state": "BA",
                                 "description": "Descrição da vaga de estágio comercial com bastante texto.",
                                 "logo": "https://bucket/a.jpg?X-Amz-Expires=900", "url": "https://candidatos.abler.com.br/vagas/1"}},
        {"id": 2, "attributes": {"title": "Estágio Vendas", "company": "SolMiranda", "city": "Salvador", "state": "BA",
                                 "description": "Outra descrição de estágio em vendas com bastante texto.",
                                 "logo": "https://bucket/b.jpg?X-Amz-Expires=900", "url": "https://candidatos.abler.com.br/vagas/2"}},
    ]
    requested: list[str] = []

    async def fake_fetch(client):
        return raw

    real_client = httpx.AsyncClient

    def handler(req):
        requested.append(str(req.url))
        return httpx.Response(200, content=PNG)

    with patch.object(abler, "_fetch_abler_vacancies", fake_fetch), \
         patch.object(abler.httpx, "AsyncClient", lambda **kw: real_client(transport=httpx.MockTransport(handler))):
        jobs = await abler.run_abler_scraper()

    assert len(jobs) == 2
    assert len(requested) == 1  # um download por empresa
    assert all(j["company_logo"].startswith("/logos/") for j in jobs)
    assert jobs[0]["logo_file"].data == PNG


@pytest.mark.asyncio
async def test_pipeline_stores_logo_and_refreshes_known_job(scraper_db):  # noqa: F811
    from src.db.database import AsyncSessionLocal
    from src.db.models import CompanyLogo, ScrapedJob

    url = "https://candidatos.abler.com.br/vagas/1"
    # Primeira coleta (antes da correção): link temporário salvo, vaga já sincronizada
    await _run(abler=[_job(url, company_logo="https://bucket/a.jpg?X-Amz-Expires=900")])
    async with AsyncSessionLocal() as session:
        job = (await session.execute(select(ScrapedJob))).scalars().one()
        job.synced = True
        await session.commit()

    logo = make_logo(PNG)
    await _run(abler=[_job(url, company_logo=logo.path, logo_file=logo)])

    async with AsyncSessionLocal() as session:
        stored_logo = (await session.execute(select(CompanyLogo))).scalars().one()
        job = (await session.execute(select(ScrapedJob))).scalars().one()
    assert stored_logo.data == PNG and stored_logo.synced is False
    assert job.company_logo == logo.path
    assert job.synced is False  # volta para o backend com o logo novo
