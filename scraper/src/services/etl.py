import logging
import time
from dataclasses import dataclass, field

from sqlalchemy.future import select
from src.db.database import AsyncSessionLocal
from src.db.models import CompanyLogo, ScrapedJob, ScrapeRun, Source
from src.scrapers.result import is_complete, raw_count
from estagio_shared.taxonomy import SourceStatus
from src.scrapers.gupy import run_gupy_scraper, run_gupy_vagaja_scraper
from src.scrapers.eureca import run_eureca_scraper
from src.scrapers.ciadeestagios import run_ciadeestagios_scraper
from src.scrapers.abler import run_abler_scraper
from src.services.dedup import is_duplicate
from src.services.job_validator import validate_job, safe_str, trunc
from src.services.logos import LOGO_PATH_PREFIX, LogoFile

logger = logging.getLogger(__name__)

# Plataformas cuja coleta traz TODAS as vagas abertas em uma única resposta.
# Só para elas é seguro fechar no backend as vagas que deixaram de aparecer.
# Gupy, Eureca e Abler ficam de fora: coleta paginada com limite ou hoje quebrada.
RECONCILE_HOSTS: dict[str, str] = {
    "Cia de Estágios": "ciadeestagios.com.br",
    # Só são reconciliadas quando a coleta da execução foi completa (ScrapedJobs.complete)
    "Eureca": "app.eureca.me",
    "Abler": "abler.in",
}


@dataclass
class PipelineResult:
    totals: dict[str, int] = field(default_factory=dict)
    # URLs válidas vistas na origem nesta execução, por plataforma
    seen_urls: dict[str, list[str]] = field(default_factory=dict)
    # Plataformas cuja listagem foi lida inteira (só essas podem ser reconciliadas)
    complete: dict[str, bool] = field(default_factory=dict)
    # Métricas por plataforma: raw, valid, new, complete, seconds, error
    stats: dict[str, dict] = field(default_factory=dict)


async def get_or_create_source(session, name: str, base_url: str, source_type: str = "json") -> Source:
    """Factory genérico: busca ou cria uma Source pelo nome."""
    result = await session.execute(select(Source).where(Source.name == name))
    source = result.scalars().first()
    if not source:
        source = Source(
            name=name,
            type=source_type,
            base_url=base_url,
            status=SourceStatus.ACTIVE
        )
        session.add(source)
        await session.commit()
        await session.refresh(source)
    return source


async def get_or_create_gupy_source(session) -> Source:
    return await get_or_create_source(session, "Gupy", "https://portal.gupy.io")


async def get_or_create_eureca_source(session) -> Source:
    return await get_or_create_source(session, "Eureca", "https://eureca.me")


async def get_or_create_ciadeestagios_source(session) -> Source:
    return await get_or_create_source(session, "Cia de Estagios", "https://ciadeestagios.com.br")


async def get_or_create_abler_source(session) -> Source:
    return await get_or_create_source(session, "Abler", "https://abler.com.br")


async def _ingest_jobs(
    session,
    jobs_data: list[dict],
    source: Source,
    existing_jobs: list[dict],
    existing_urls: set[str],
    platform_label: str,
) -> int:
    """Pipeline interno: valida, deduplica e cria ScrapedJob no DB."""
    jobs_added = 0
    for job_data in jobs_data:
        is_valid, reason = validate_job(job_data)
        if not is_valid:
            logger.warning(
                "[ETL] Ignorando vaga %s inválida '%s': %s",
                platform_label, safe_str(job_data.get('title')), reason
            )
            continue

        logo_file: LogoFile | None = job_data.get("logo_file")
        if logo_file:
            await _store_logo(session, logo_file)

        if job_data.get("source_url") in existing_urls:
            await _refresh_hosted_logo(session, job_data)
            continue

        if not is_duplicate(job_data, existing_jobs, existing_urls):
            new_job = ScrapedJob(
                title=trunc(job_data["title"], 255),
                company=trunc(job_data["company"], 255),
                location=trunc(job_data["location"], 255),
                modality=job_data["modality"],
                area=job_data["area"],
                description=job_data["description"],
                salary=trunc(job_data.get("salary"), 255),
                company_logo=trunc(job_data.get("company_logo"), 1000),
                source_url=trunc(job_data["source_url"], 1000),
                source_id=trunc(job_data.get("source_id", ""), 255),
                posted_at=job_data.get("posted_at"),
                benefits=job_data.get("benefits"),
                requirements=job_data.get("requirements"),
                deadline=job_data.get("deadline"),
                is_pcd=bool(job_data.get("is_pcd", False)),
                contract_type=trunc(job_data.get("contract_type"), 50),
                duration_months=job_data.get("duration_months"),
                salary_min_cents=job_data.get("salary_min_cents"),
                salary_max_cents=job_data.get("salary_max_cents"),
                source_uuid=source.id,
                synced=False
            )
            session.add(new_job)
            existing_jobs.append(job_data)
            if job_data.get("source_url"):
                existing_urls.add(job_data["source_url"])
            jobs_added += 1
    return jobs_added


async def _store_logo(session, logo: LogoFile) -> None:
    """Grava o logo uma vez (o hash do conteúdo é a chave)."""
    if await session.get(CompanyLogo, logo.hash) is None:
        session.add(CompanyLogo(hash=logo.hash, content_type=logo.content_type, data=logo.data))
        await session.flush()


async def _refresh_hosted_logo(session, job_data: dict) -> None:
    """Vaga já coletada com link de logo temporário: passa a usar o logo salvo e reenvia ao backend."""
    logo = job_data.get("company_logo")
    if not logo or not logo.startswith(LOGO_PATH_PREFIX):
        return
    existing = await session.scalar(select(ScrapedJob).where(ScrapedJob.source_url == job_data["source_url"]))
    if existing is not None and existing.company_logo != logo:
        existing.company_logo = logo
        existing.synced = False


def _seen(jobs: list[dict]) -> list[str]:
    return [j["source_url"] for j in jobs if j.get("source_url")]


async def run_pipeline() -> PipelineResult:
    """Coleta todas as plataformas e grava as vagas novas no banco local.

    Sequência: Cia de Estágios, Eureca, Gupy, Gupy Vaga-Já, Abler.
    A sincronização com o backend é feita pelo chamador (main._etl_job).
    """
    logger.info("Iniciando pipeline de extração de vagas...")
    result = PipelineResult()

    async with AsyncSessionLocal() as session:
        sources = {
            "Cia de Estágios": await get_or_create_ciadeestagios_source(session),
            "Eureca": await get_or_create_eureca_source(session),
            "Gupy": await get_or_create_gupy_source(session),
            "Gupy Vaga-Já": await get_or_create_gupy_source(session),
            "Abler": await get_or_create_abler_source(session),
        }

        existing = (await session.execute(select(ScrapedJob))).scalars().all()
        existing_jobs = [
            {"title": j.title, "company": j.company, "location": j.location, "source_url": j.source_url}
            for j in existing
        ]
        existing_urls: set[str] = {j.source_url for j in existing if j.source_url}

        scrapers = [
            ("Cia de Estágios", run_ciadeestagios_scraper, {}),
            ("Eureca", run_eureca_scraper, {"limit": 2000}),
            ("Gupy", run_gupy_scraper, {"limit": 2000, "known_urls": existing_urls}),
            ("Gupy Vaga-Já", run_gupy_vagaja_scraper, {"limit": 500}),
            ("Abler", run_abler_scraper, {}),
        ]
        for platform, scraper, kwargs in scrapers:
            logger.info("Buscando vagas em %s...", platform)
            started = time.monotonic()
            error = None
            try:
                jobs = await scraper(**kwargs)
            except Exception as exc:
                logger.exception("Falha no scraper %s", platform)
                jobs = []
                error = f"{type(exc).__name__}: {exc}"[:500]
            logger.info("Encontradas %d vagas válidas em %s.", len(jobs), platform)
            if not jobs:
                # Em nível de erro: Gupy e Eureca passaram meses zeradas sem ninguém notar
                logger.error("FONTE ZERADA: %s não retornou vagas válidas nesta execução.", platform)
            result.seen_urls[platform] = _seen(jobs)
            result.complete[platform] = is_complete(jobs)
            result.totals[platform] = await _ingest_jobs(
                session, jobs, sources[platform], existing_jobs, existing_urls, platform
            )
            stats = {
                "raw": raw_count(jobs),
                "valid": len(jobs),
                "new": result.totals[platform],
                "complete": result.complete[platform],
                "seconds": round(time.monotonic() - started, 1),
                "error": error,
            }
            result.stats[platform] = stats
            session.add(ScrapeRun(platform=platform, **stats))

        total_added = sum(result.totals.values())
        # Sempre: além das vagas novas, há logos gravados e vagas antigas com logo atualizado
        await session.commit()

    logger.info("Finalizado pipeline ETL. Total de novas vagas adicionadas: %d", total_added)
    for platform, st in result.stats.items():
        logger.info(
            "Fonte %-16s brutas=%-5d válidas=%-5d novas=%-5d completa=%-5s %.0fs%s",
            platform, st["raw"], st["valid"], st["new"], st["complete"], st["seconds"],
            f" erro={st['error']}" if st["error"] else "",
        )
    return result
