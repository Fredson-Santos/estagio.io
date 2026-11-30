import base64
import binascii
import hashlib
import re
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import verify_admin_key
from app.db.database import get_db
from app.db.models import CompanyLogo, Job, Source
from app.schemas.ingest import (
    ExpireRequest,
    ExpireResponse,
    ExpireStaleRequest,
    IngestJobItem,
    IngestRequest,
    IngestResponse,
    LogoIngestRequest,
    LogoIngestResponse,
    SeenRequest,
    SeenResponse,
)
from app.services.courses import encode_courses, match_courses
from app.services.dedup import find_existing_urls
from app.services.logos import LOGO_PATH_PREFIX, MAX_LOGO_BYTES, sniff_image_type
from estagio_shared.taxonomy import JobArea, JobModality, JobStatus, SourceStatus

router = APIRouter()

# Limite de parâmetros por cláusula IN (seguro para SQLite e PostgreSQL)
_IN_CHUNK = 500
_HOST_RE = re.compile(r"^[a-z0-9-]+(\.[a-z0-9-]+)+$")


def _chunks(items: list[str], size: int = _IN_CHUNK):
    for i in range(0, len(items), size):
        yield items[i : i + size]


def _validate_enums(item: IngestJobItem) -> str | None:
    """Retorna mensagem de erro se area/modality invalidos, senao None."""
    try:
        JobArea(item.area)
    except ValueError:
        return f"area invalida: {item.area}"
    try:
        JobModality(item.modality)
    except ValueError:
        return f"modality invalida: {item.modality}"
    return None


async def _get_or_create_source(
    session: AsyncSession, name: str | None, source_url: str
) -> Source:
    """Cria Source se name fornecido; senao deriva do host da source_url."""
    if not name:
        from urllib.parse import urlparse

        host = urlparse(source_url).netloc or "unknown"
        name = host
    existing = await session.scalar(select(Source).where(Source.name == name))
    if existing:
        return existing
    source = Source(
        name=name,
        type="ingest",
        base_url="",
        status=SourceStatus.ACTIVE,
    )
    session.add(source)
    await session.flush()
    return source


@router.post("/ingest", response_model=IngestResponse, dependencies=[Depends(verify_admin_key)])
async def ingest_jobs(
    request: IngestRequest,
    db: AsyncSession = Depends(get_db),
):
    inserted = 0
    duplicated = 0
    errors: list[str] = []

    urls = [item.source_url for item in request.items]
    existing_urls = await find_existing_urls(db, urls)

    sources_cache: dict[str, Source] = {}

    for idx, item in enumerate(request.items):
        err = _validate_enums(item)
        if err:
            errors.append(f"item[{idx}]: {err}")
            continue

        if item.source_url in existing_urls:
            duplicated += 1
            # Vaga já existente que agora tem logo hospedado (antes era um link temporário que expirou)
            if item.company_logo and item.company_logo.startswith(LOGO_PATH_PREFIX):
                await db.execute(
                    update(Job)
                    .where(Job.source_url == item.source_url, Job.company_logo.is_distinct_from(item.company_logo))
                    .values(company_logo=item.company_logo)
                )
            continue

        source = sources_cache.get(item.source_name or "")
        if source is None:
            source = await _get_or_create_source(db, item.source_name, item.source_url)
            sources_cache[item.source_name or source.name] = source

        job = Job(
            title=item.title,
            company=item.company,
            location=item.location,
            modality=JobModality(item.modality),
            area=JobArea(item.area),
            description=item.description,
            salary=item.salary,
            company_logo=item.company_logo,
            source_url=item.source_url,
            source_id=item.source_id,
            posted_at=item.posted_at,
            source_uuid=source.id,
            status=JobStatus.ACTIVE,
            is_active=True,
            is_featured=False,
            benefits=item.benefits,
            requirements=item.requirements,
            deadline=item.deadline,
            is_pcd=item.is_pcd,
            contract_type=item.contract_type,
            duration_months=item.duration_months,
            salary_min_cents=item.salary_min_cents,
            salary_max_cents=item.salary_max_cents,
            last_seen_at=datetime.now(timezone.utc),
            courses=encode_courses(match_courses(item.title, item.description)),
        )
        # Savepoint por item: uma duplicata (corrida de UNIQUE) não desfaz o lote inteiro
        try:
            async with db.begin_nested():
                db.add(job)
            inserted += 1
        except IntegrityError:
            duplicated += 1
        existing_urls.add(item.source_url)

    await db.commit()
    return IngestResponse(inserted=inserted, duplicated=duplicated, errors=errors)


@router.post("/ingest/logos", response_model=LogoIngestResponse, dependencies=[Depends(verify_admin_key)])
async def ingest_logos(
    request: LogoIngestRequest,
    db: AsyncSession = Depends(get_db),
):
    """Recebe logos baixados pelo scraper. O conteúdo é conferido: hash, tamanho e tipo real da imagem."""
    stored = 0
    existing = 0
    errors: list[str] = []
    for idx, item in enumerate(request.items):
        try:
            data = base64.b64decode(item.data_base64, validate=True)
        except (binascii.Error, ValueError):
            errors.append(f"item[{idx}]: base64 inválido")
            continue
        if len(data) > MAX_LOGO_BYTES:
            errors.append(f"item[{idx}]: maior que {MAX_LOGO_BYTES} bytes")
            continue
        content_type = sniff_image_type(data)
        if content_type is None or content_type != item.content_type:
            errors.append(f"item[{idx}]: não é PNG/JPEG/WebP/GIF")
            continue
        if hashlib.sha256(data).hexdigest()[:32] != item.hash:
            errors.append(f"item[{idx}]: hash não confere")
            continue
        if await db.get(CompanyLogo, item.hash) is not None:
            existing += 1
            continue
        db.add(CompanyLogo(hash=item.hash, content_type=content_type, data=data))
        stored += 1
    await db.commit()
    return LogoIngestResponse(stored=stored, existing=existing, errors=errors)


@router.post("/expire", response_model=ExpireResponse, dependencies=[Depends(verify_admin_key)])
async def expire_jobs(
    request: ExpireRequest,
    db: AsyncSession = Depends(get_db),
):
    if not request.expired_urls:
        return ExpireResponse(expired=0)

    result = await db.execute(
        update(Job)
        .where(Job.source_url.in_(request.expired_urls), Job.is_active == True)
        .values(
            is_active=False,
            status=JobStatus.CLOSED,
            closed_at=datetime.now(timezone.utc),
        )
    )
    await db.commit()
    return ExpireResponse(expired=result.rowcount or 0)


@router.post("/seen", response_model=SeenResponse, dependencies=[Depends(verify_admin_key)])
async def mark_seen(
    request: SeenRequest,
    db: AsyncSession = Depends(get_db),
):
    """Registra que as URLs foram vistas na origem na última execução do scraper."""
    urls = list(dict.fromkeys(request.urls))
    if not urls:
        return SeenResponse(updated=0)

    now = datetime.now(timezone.utc)
    updated = 0
    for chunk in _chunks(urls):
        result = await db.execute(
            update(Job)
            .where(Job.source_url.in_(chunk), Job.is_active == True)
            .values(last_seen_at=now)
        )
        updated += result.rowcount or 0
    await db.commit()
    return SeenResponse(updated=updated)


@router.post("/expire-stale", response_model=ExpireResponse, dependencies=[Depends(verify_admin_key)])
async def expire_stale_jobs(
    request: ExpireStaleRequest,
    db: AsyncSession = Depends(get_db),
):
    """Fecha vagas ativas de um host que não são vistas na origem há `older_than_hours`.

    O scraper só deve chamar este endpoint para plataformas cuja coleta foi completa,
    senão vagas ainda abertas seriam fechadas.
    """
    host = request.host.strip().lower()
    if not _HOST_RE.match(host):
        raise HTTPException(status_code=422, detail="host inválido")

    cutoff = datetime.now(timezone.utc) - timedelta(hours=request.older_than_hours)
    # Casa o host exato ou qualquer subdomínio dele (https://app.<host>/...)
    host_match = Job.source_url.like(f"%://{host}/%") | Job.source_url.like(f"%.{host}/%")
    stale = (Job.last_seen_at.is_(None)) | (Job.last_seen_at < cutoff)

    result = await db.execute(
        update(Job)
        .where(Job.is_active == True, host_match, stale)
        .values(
            is_active=False,
            status=JobStatus.CLOSED,
            closed_at=datetime.now(timezone.utc),
        )
        .execution_options(synchronize_session=False)
    )
    await db.commit()
    return ExpireResponse(expired=result.rowcount or 0)


@router.get("/active-urls", response_model=list[str], dependencies=[Depends(verify_admin_key)])
async def list_active_urls(db: AsyncSession = Depends(get_db)):
    """URLs de todas as vagas ativas, para a checagem de expiração do scraper."""
    result = await db.execute(select(Job.source_url).where(Job.is_active == True))
    return [row[0] for row in result.all()]
