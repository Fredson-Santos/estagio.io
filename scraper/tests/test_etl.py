"""Testes do pipeline ETL: campos completos no banco local e URLs vistas por plataforma."""
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio
from sqlalchemy.future import select

from estagio_shared.taxonomy import JobArea, JobModality


def _job(url: str, **extra) -> dict:
    base = {
        "title": "Estágio em Engenharia",
        "company": "ACME",
        "location": "Campinas, SP",
        "modality": JobModality.ONSITE,
        "area": JobArea.ENGENHARIA_OUTRAS,
        "description": "Descrição completa da vaga com mais de trinta caracteres.",
        "source_url": url,
        "source_id": url,
    }
    base.update(extra)
    return base


@pytest_asyncio.fixture
async def scraper_db():
    from src.db.database import Base, engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


def _patch_scrapers(**by_name):
    names = {
        "cia": "src.services.etl.run_ciadeestagios_scraper",
        "eureca": "src.services.etl.run_eureca_scraper",
        "gupy": "src.services.etl.run_gupy_scraper",
        "vagaja": "src.services.etl.run_gupy_vagaja_scraper",
        "abler": "src.services.etl.run_abler_scraper",
    }
    patches = []
    for key, target in names.items():
        value = by_name.get(key, [])
        if isinstance(value, Exception):
            patches.append(patch(target, new=AsyncMock(side_effect=value)))
        else:
            patches.append(patch(target, new=AsyncMock(return_value=value)))
    return patches


async def _run(**by_name):
    from src.services.etl import run_pipeline
    patches = _patch_scrapers(**by_name)
    for p in patches:
        p.start()
    try:
        return await run_pipeline()
    finally:
        for p in patches:
            p.stop()


@pytest.mark.asyncio
async def test_pipeline_persists_extra_fields(scraper_db):
    deadline = datetime(2026, 12, 31, tzinfo=timezone.utc)
    job = _job(
        "https://app.ciadeestagios.com.br/vagas/1",
        benefits="VT, VR",
        requirements="Excel",
        deadline=deadline,
        is_pcd=True,
        contract_type="Estágio",
        duration_months=12,
        salary_min_cents=150000,
        salary_max_cents=180000,
    )
    result = await _run(cia=[job])
    assert result.totals["Cia de Estágios"] == 1

    from src.db.database import AsyncSessionLocal
    from src.db.models import ScrapedJob
    async with AsyncSessionLocal() as session:
        stored = (await session.execute(select(ScrapedJob))).scalars().one()
    assert stored.benefits == "VT, VR"
    assert stored.requirements == "Excel"
    assert stored.deadline.replace(tzinfo=timezone.utc) == deadline
    assert stored.is_pcd is True
    assert stored.contract_type == "Estágio"
    assert stored.duration_months == 12
    assert (stored.salary_min_cents, stored.salary_max_cents) == (150000, 180000)


@pytest.mark.asyncio
async def test_pipeline_reports_seen_urls_including_known_jobs(scraper_db):
    cia = [_job("https://app.ciadeestagios.com.br/vagas/1")]
    await _run(cia=cia)
    # Segunda execução: a vaga já existe localmente, mas precisa constar como vista
    result = await _run(cia=cia, abler=[_job("https://x.abler.com.br/v/9", title="Estágio Marketing", company="Beta")])
    assert result.totals["Cia de Estágios"] == 0
    assert result.seen_urls["Cia de Estágios"] == ["https://app.ciadeestagios.com.br/vagas/1"]
    assert result.seen_urls["Abler"] == ["https://x.abler.com.br/v/9"]
    assert result.seen_urls["Gupy"] == []


@pytest.mark.asyncio
async def test_pipeline_survives_scraper_exception(scraper_db):
    result = await _run(gupy=RuntimeError("API mudou"), cia=[_job("https://app.ciadeestagios.com.br/vagas/2")])
    assert result.seen_urls["Gupy"] == []
    assert result.totals["Cia de Estágios"] == 1


@pytest.mark.asyncio
async def test_pipeline_records_stats_and_completeness(scraper_db, caplog):
    from src.scrapers.result import ScrapedJobs
    from src.db.database import AsyncSessionLocal
    from src.db.models import ScrapeRun

    cia = ScrapedJobs([_job("https://app.ciadeestagios.com.br/vagas/1")], raw=3, complete=True)
    with caplog.at_level("ERROR"):
        result = await _run(cia=cia, abler=ScrapedJobs([], raw=0, complete=False))

    assert result.complete["Cia de Estágios"] is True
    assert result.complete["Abler"] is False
    assert result.stats["Cia de Estágios"] | {"seconds": 0} == {
        "raw": 3, "valid": 1, "new": 1, "complete": True, "seconds": 0, "error": None,
    }
    # Lista comum (sem métricas) conta como coleta incompleta
    assert result.complete["Gupy"] is False
    assert "FONTE ZERADA: Abler" in caplog.text

    async with AsyncSessionLocal() as session:
        runs = (await session.execute(select(ScrapeRun))).scalars().all()
    assert {r.platform for r in runs} == {"Cia de Estágios", "Eureca", "Gupy", "Gupy Vaga-Já", "Abler"}


@pytest.mark.asyncio
async def test_pipeline_records_scraper_exception(scraper_db):
    result = await _run(gupy=RuntimeError("API fora"))
    assert result.stats["Gupy"]["error"] == "RuntimeError: API fora"
    assert result.stats["Gupy"]["valid"] == 0
