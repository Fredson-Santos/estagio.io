import base64
import logging
from urllib.parse import urlparse
import httpx
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from src.db.database import AsyncSessionLocal
from src.db.models import CompanyLogo, ScrapedJob

logger = logging.getLogger(__name__)


async def sync_logos(backend_url: str, api_key: str, batch_size: int = 20) -> int:
    """Envia os logos ainda não sincronizados para POST /api/v1/ingest/logos.

    Roda antes das vagas, para que /logos/<hash> já exista quando a vaga aparecer no site.
    """
    url = f"{backend_url.rstrip('/')}/api/v1/ingest/logos"
    headers = {"X-Admin-Key": api_key}
    sent = 0
    while True:
        async with AsyncSessionLocal() as session:
            logos = (
                await session.execute(select(CompanyLogo).where(CompanyLogo.synced == False).limit(batch_size))
            ).scalars().all()
            if not logos:
                return sent
            items = [
                {
                    "hash": logo.hash,
                    "content_type": logo.content_type,
                    "data_base64": base64.b64encode(logo.data).decode("ascii"),
                }
                for logo in logos
            ]
            try:
                async with httpx.AsyncClient(timeout=30.0) as client:
                    resp = await client.post(url, json={"items": items}, headers=headers)
                    resp.raise_for_status()
            except httpx.HTTPError as exc:
                logger.error("sync_logos falhou: %s", exc)
                return sent
            for logo in logos:
                logo.synced = True
            await session.commit()
            sent += len(logos)
            logger.info("sync_logos: %d logos enviados.", len(logos))


async def sync_to_backend(backend_url: str, api_key: str, batch_size: int = 100) -> dict:
    """Envia todas as vagas com synced=False em lotes para POST /api/v1/ingest no backend."""
    await sync_logos(backend_url, api_key)
    total_inserted = 0
    total_duplicated = 0
    errors: list[str] = []

    headers = {"X-Admin-Key": api_key}
    url = f"{backend_url.rstrip('/')}/api/v1/ingest"

    while True:
        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(ScrapedJob)
                .options(selectinload(ScrapedJob.source))
                .where(ScrapedJob.synced == False)
                .limit(batch_size)
            )
            jobs = result.scalars().all()
            if not jobs:
                break

            items = []
            for j in jobs:
                items.append({
                    "title": j.title,
                    "company": j.company,
                    "location": j.location,
                    "modality": j.modality.value if hasattr(j.modality, "value") else str(j.modality),
                    "area": j.area.value if hasattr(j.area, "value") else str(j.area),
                    "description": j.description,
                    "salary": j.salary,
                    "salary_min_cents": j.salary_min_cents,
                    "salary_max_cents": j.salary_max_cents,
                    "company_logo": j.company_logo,
                    "source_url": j.source_url,
                    "source_id": j.source_id,
                    "posted_at": j.posted_at.isoformat() if j.posted_at else None,
                    "benefits": j.benefits,
                    "requirements": j.requirements,
                    "deadline": j.deadline.isoformat() if j.deadline else None,
                    "is_pcd": j.is_pcd,
                    "contract_type": j.contract_type,
                    "duration_months": j.duration_months,
                    "source_name": j.source.name if j.source else None,
                })

            try:
                async with httpx.AsyncClient(timeout=30.0) as client:
                    resp = await client.post(url, json={"items": items}, headers=headers)
                    resp.raise_for_status()
                    data = resp.json()

                    for j in jobs:
                        j.synced = True
                    await session.commit()

                    total_inserted += data.get("inserted", 0)
                    total_duplicated += data.get("duplicated", 0)
                    if data.get("errors"):
                        errors.extend(data["errors"])
                    logger.info("sync_to_backend: lote de %d vagas sincronizado (inseridos: %d).", len(jobs), data.get("inserted", 0))
            except httpx.HTTPError as exc:
                logger.error("sync_to_backend falhou ao conectar ao backend: %s", exc)
                errors.append(str(exc))
                break

    return {"inserted": total_inserted, "duplicated": total_duplicated, "errors": errors}



async def sync_expirations(backend_url: str, api_key: str, expired_urls: list[str]) -> dict:
    """Envia URLs de vagas expiradas para POST /api/v1/expire no backend."""
    if not expired_urls:
        return {"expired": 0}

    headers = {"X-Admin-Key": api_key}
    url = f"{backend_url.rstrip('/')}/api/v1/expire"

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(url, json={"expired_urls": expired_urls}, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            logger.info("sync_expirations: %d vagas expiradas no backend.", data.get("expired", 0))
            return data
    except httpx.HTTPError as exc:
        logger.error("sync_expirations falhou ao enviar expiradas: %s", exc)
        return {"expired": 0, "error": str(exc)}


SEEN_CHUNK = 1000


async def report_seen_and_reconcile(
    backend_url: str,
    api_key: str,
    seen_urls: dict[str, list[str]],
    reconcile_hosts: dict[str, str],
    stale_after_hours: int,
    complete: dict[str, bool] | None = None,
) -> dict:
    """Informa ao backend as URLs vistas e fecha vagas sumidas das plataformas reconciliáveis.

    Uma plataforma só é reconciliada se retornou vagas nesta execução: coleta vazia
    (erro, bloqueio, API fora do ar) nunca fecha vagas.
    """
    headers = {"X-Admin-Key": api_key}
    base = backend_url.rstrip("/")
    all_urls = list(dict.fromkeys(u for urls in seen_urls.values() for u in urls))
    summary: dict = {"seen": 0, "expired": {}}

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            for i in range(0, len(all_urls), SEEN_CHUNK):
                resp = await client.post(
                    f"{base}/api/v1/seen", json={"urls": all_urls[i : i + SEEN_CHUNK]}, headers=headers
                )
                resp.raise_for_status()
                summary["seen"] += resp.json().get("updated", 0)

            for platform, host in reconcile_hosts.items():
                if not seen_urls.get(platform):
                    logger.warning("Reconciliação de %s ignorada: nenhuma vaga coletada.", platform)
                    continue
                # Coleta parcial (erro no meio, limite de páginas) faria vagas abertas parecerem sumidas
                if complete is not None and not complete.get(platform):
                    logger.warning("Reconciliação de %s ignorada: coleta incompleta.", platform)
                    continue
                resp = await client.post(
                    f"{base}/api/v1/expire-stale",
                    json={"host": host, "older_than_hours": stale_after_hours},
                    headers=headers,
                )
                resp.raise_for_status()
                summary["expired"][platform] = resp.json().get("expired", 0)
    except httpx.HTTPError as exc:
        logger.error("report_seen_and_reconcile falhou: %s", exc)
        summary["error"] = str(exc)
        return summary

    logger.info("Reconciliação: %d vagas confirmadas, expiradas por plataforma: %s", summary["seen"], summary["expired"])
    return summary


async def fetch_active_urls(backend_url: str, api_key: str) -> list[str]:
    """URLs de todas as vagas ativas no backend (base da checagem de expiração)."""
    url = f"{backend_url.rstrip('/')}/api/v1/active-urls"
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.get(url, headers={"X-Admin-Key": api_key})
        resp.raise_for_status()
        return resp.json()
