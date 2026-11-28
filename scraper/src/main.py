"""Entrypoint do serviço scraper.

- Executa o pipeline ETL imediatamente e agendado via APScheduler.
- Expõe endpoints /health e /run (POST autenticado) na porta 9090.
- Executa limpeza periódica de registros antigos e verificação de expiração.
"""
import asyncio
from datetime import datetime, timedelta, timezone
import logging
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI, Header, HTTPException, status
from sqlalchemy import delete
import uvicorn

from src.config import settings
from src.db.database import AsyncSessionLocal, engine, Base
from src.db.models import ScrapedJob
from src.services.etl import RECONCILE_HOSTS, run_pipeline
from src.services.sync import (
    fetch_active_urls,
    report_seen_and_reconcile,
    sync_expirations,
    sync_to_backend,
)
from src.services.health_check import check_expired_urls

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("scraper")


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


# Impede execuções simultâneas (agendada + /run manual) escrevendo no mesmo SQLite
_etl_lock = asyncio.Lock()
# Referências às tasks disparadas, para não serem coletadas pelo GC no meio da execução
_background_tasks: set[asyncio.Task] = set()


def _spawn(coro) -> asyncio.Task:
    task = asyncio.create_task(coro)
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)
    return task


async def _etl_job():
    if _etl_lock.locked():
        logger.warning("Pipeline ETL já em execução; disparo ignorado.")
        return
    async with _etl_lock:
        try:
            result = await run_pipeline()
            await sync_to_backend(settings.BACKEND_URL, settings.BACKEND_API_KEY)
            await report_seen_and_reconcile(
                settings.BACKEND_URL,
                settings.BACKEND_API_KEY,
                result.seen_urls,
                RECONCILE_HOSTS,
                settings.STALE_AFTER_HOURS,
            )
        except Exception:
            logger.exception("Falha ao executar o pipeline ETL agendado/disparado")


async def _cleanup_job():
    """Deleta vagas sincronizadas há mais de 30 dias."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=30)
    try:
        async with AsyncSessionLocal() as session:
            stmt = delete(ScrapedJob).where(
                ScrapedJob.synced == True,
                ScrapedJob.scraped_at < cutoff
            )
            result = await session.execute(stmt)
            await session.commit()
            logger.info("Cleanup: %d vagas sincronizadas antigas foram removidas.", result.rowcount)
    except Exception:
        logger.exception("Falha ao executar o cleanup_job")


async def _check_expired_job():
    """Checa na origem todas as vagas ativas do backend e envia as expiradas.

    A lista vem do backend (e não do SQLite local), porque o cleanup apaga do
    SQLite as vagas com mais de 30 dias, que nunca mais seriam verificadas.
    """
    try:
        urls = await fetch_active_urls(settings.BACKEND_URL, settings.BACKEND_API_KEY)
        if not urls:
            return
        logger.info("Checando expiração de %d vagas ativas...", len(urls))
        expired = await check_expired_urls(urls)
        logger.info("Checagem de expiração: %d de %d vagas encerradas na origem.", len(expired), len(urls))
        if expired:
            await sync_expirations(settings.BACKEND_URL, settings.BACKEND_API_KEY, expired)
    except Exception:
        logger.exception("Falha ao executar o check_expired_job")


def create_app() -> FastAPI:
    app = FastAPI(title="estagio.io Scraper API")

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.post("/run", status_code=status.HTTP_202_ACCEPTED)
    async def run(x_admin_key: str | None = Header(None, alias="X-Admin-Key")):
        import hmac as _hmac
        expected_key = settings.BACKEND_API_KEY
        if not expected_key:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="BACKEND_API_KEY não configurada",
            )
        if not x_admin_key or not _hmac.compare_digest(x_admin_key, expected_key):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Não autorizado")

        if _etl_lock.locked():
            return {"message": "Pipeline já está em execução", "status": "running"}
        _spawn(_etl_job())
        return {"message": "Pipeline de scrapers disparado", "status": "triggered"}

    return app


app = create_app()


async def _run_health_server():
    app = create_app()
    config = uvicorn.Config(app, host="0.0.0.0", port=9090, log_level="warning")
    server = uvicorn.Server(config)
    await server.serve()


async def main():
    await init_db()
    interval = settings.ETL_INTERVAL_HOURS

    scheduler = AsyncIOScheduler()
    if interval and interval > 0:
        scheduler.add_job(
            _etl_job,
            "interval",
            hours=interval,
            id="etl_pipeline",
            max_instances=1,
            coalesce=True,
        )
        scheduler.add_job(
            _cleanup_job,
            "cron",
            hour=3,
            minute=0,
            id="cleanup_job",
            max_instances=1,
            coalesce=True,
        )
        scheduler.add_job(
            _check_expired_job,
            "cron",
            hour=3,
            minute=30,
            id="check_expired_job",
            max_instances=1,
            coalesce=True,
        )
        scheduler.start()
        logger.info("Scraper agendado (ETL: a cada %dh, Cleanup: 03:00 UTC, Expired: 03:30 UTC).", interval)

    health_task = asyncio.create_task(_run_health_server())
    logger.info("Servidor HTTP do scraper iniciado na porta 9090.")

    # Primeira execução imediata
    logger.info("Executando primeiro pipeline ETL...")
    _spawn(_etl_job())

    try:
        while True:
            await asyncio.sleep(3600)
    except KeyboardInterrupt:
        scheduler.shutdown(wait=False)
        health_task.cancel()
        logger.info("Scraper encerrado.")


if __name__ == "__main__":
    asyncio.run(main())
