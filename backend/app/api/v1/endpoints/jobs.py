import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import joinedload
from sqlalchemy import case, func, text
from typing import Literal, Optional
from uuid import UUID

from app.db.database import get_db
from app.db.models import Job, JobClick, Source
from app.schemas.job import CompanyCount, CourseFacet, JobFacetsResponse, JobResponse, PaginatedJobResponse, JobUpdate, SitemapJob
from app.schemas.platform import PlatformResponse
from estagio_shared.taxonomy import JobArea, JobModality, JobStatus
from app.core.rate_limit import limiter
from app.services.courses import COURSES, course_condition, decode_courses
from app.core.security import verify_admin_key

router = APIRouter()


# --- Normalização de plataformas -------------------------------------------
# O campo Source.name no banco possui mais de 600 entradas individuais devido
# aos subdomínios (ex: bmw.gupy.io, bauducco.gupy.io). Este dicionário e a
# função de fallback agrupam essas entradas em plataformas amigáveis.

_PLATFORM_KNOWN: list[tuple[str, str, str]] = [
    # (substring case-insensitive encontrada em Source.name, slug, name amigável)
    ("gupy", "gupy", "Gupy"),
    ("ciadeestagios", "ciadeestagios", "Cia de Estágios"),
    ("cia de estagios", "ciadeestagios", "Cia de Estágios"),
    ("eureca", "eureca", "Eureca"),
    ("abler", "abler", "Abler"),
    ("vaga-ja", "vaga-ja", "Vaga Já"),
    ("vaga ja", "vaga-ja", "Vaga Já"),
]


def _slugify(value: str) -> str:
    """Converte texto em slug ASCII minúsculo (ex: 'Cia de Estágios' -> 'cia-de-estagios')."""
    slug = value.lower().strip()
    slug = re.sub(r"[^a-z0-9]+", "-", slug)
    slug = slug.strip("-")
    return slug or "plataforma"


def _normalize_platform(source_name: str) -> tuple[str, str]:
    """Retorna (slug, name amigável) para um Source.name, agregando subdomínios."""
    if not source_name:
        return ("plataforma", "Plataforma")

    lower = source_name.lower()

    for needle, slug, friendly in _PLATFORM_KNOWN:
        if needle in lower:
            return (slug, friendly)

    # Fallback dinâmico: extrai domínio "limpo" se source_name parece uma URL/host.
    host_match = re.search(r"([a-z0-9-]+\.[a-z]{2,})(?:/|$)", lower)
    if host_match:
        host = host_match.group(1)
        # descarta subdomínio tı́pico (empresa.gupy.io já tratado acima, então aqui
        # pega só ramos não-mapeados e usa a parte principal do host)
        parts = host.split(".")
        if len(parts) >= 2:
            label = parts[-2]
        else:
            label = host
        friendly = label.capitalize()
        return (_slugify(label), friendly)

    # último fallback: capitaliza o próprio Source.name
    return (_slugify(source_name), source_name.strip().capitalize())


@router.get("", response_model=PaginatedJobResponse)
@limiter.limit("60/minute")
async def list_jobs(
    request: Request,
    q: Optional[str] = None,
    area: Optional[JobArea] = None,
    location: Optional[str] = None,
    modality: Optional[JobModality] = None,
    platform: Optional[str] = Query(None, description="Slug ou nome (parcial) da plataforma"),
    company: Optional[list[str]] = Query(None, description="Nome exato da empresa; repita para várias grafias"),
    course: Optional[str] = Query(None, description="Slug do curso (ex.: pedagogia, engenharia-civil)"),
    sort: Literal["recent", "company", "title"] = Query("recent", description="Ordenação de toda a lista (não só da página)"),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    featured: bool = Query(False),
    db: AsyncSession = Depends(get_db)
):
    query = select(Job).options(joinedload(Job.source)).where(Job.is_active == True)

    if q:
        if db.bind and db.bind.dialect.name == "postgresql":
            # PostgreSQL: use the search_vector GIN index for full-text search
            query = query.where(
                text("jobs.search_vector @@ websearch_to_tsquery('portuguese', unaccent(:q))")
            ).params(q=q)
        else:
            # SQLite / other dialects: fall back to ILIKE on title and company
            from sqlalchemy import or_
            safe_q = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            query = query.where(or_(
                Job.title.ilike(f"%{safe_q}%", escape="\\"),
                Job.company.ilike(f"%{safe_q}%", escape="\\")
            ))
    if modality:
        query = query.where(Job.modality == modality)
    if area:
        query = query.where(Job.area == area)
    if location:
        safe_loc = location.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        if db.bind and db.bind.dialect.name == "postgresql":
            query = query.where(
                text("unaccent(jobs.location) ILIKE unaccent(:loc)")
            ).params(loc=f"%{safe_loc}%")
        else:
            query = query.where(Job.location.ilike(f"%{safe_loc}%", escape="\\"))

    if course:
        if course not in COURSES:
            raise HTTPException(status_code=422, detail="curso inválido")
        query = query.where(course_condition(course))
    if company:
        names = [c.strip() for c in company if c and c.strip()][:20]
        if names:
            query = query.where(Job.company.in_(names))

    if featured:
        query = query.where(Job.is_featured == True)

    if platform:
        # JOIN explícito com Source -- muito mais performático que EXISTS()
        # em PostgreSQL. Combina com slug (ex: "gupy") ou nome parcial.
        query = query.join(Job.source).where(
            func.lower(Source.name).contains(platform.lower())
        )

    count_query = select(func.count()).select_from(query.subquery())
    total = await db.scalar(count_query) or 0

    if sort == "company":
        query = query.order_by(func.lower(func.trim(Job.company)), Job.posted_at.desc().nulls_last(), Job.id)
    elif sort == "title":
        query = query.order_by(func.lower(func.trim(Job.title)), Job.posted_at.desc().nulls_last(), Job.id)
    elif q and db.bind and db.bind.dialect.name == "postgresql":
        # Ordena por relevância (ts_rank) primeiro, depois por data
        query = query.order_by(
            text(
                "ts_rank(jobs.search_vector, websearch_to_tsquery('portuguese', unaccent(:rank_q))) DESC"
            ).bindparams(rank_q=q),
            Job.posted_at.desc().nulls_last(),
            Job.id,
        )
    elif q:
        # SQLite: correspondência exata no título tem prioridade sobre company
        safe_q_rank = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        query = query.order_by(
            case(
                (Job.title.ilike(f"%{safe_q_rank}%", escape="\\"), 0),
                else_=1,
            ),
            Job.posted_at.desc().nulls_last(),
            Job.id,
        )
    else:
        # Desempate por id: muitas vagas têm a mesma data, e sem ele a paginação repete/pula vagas
        query = query.order_by(Job.posted_at.desc().nulls_last(), Job.id)

    query = query.offset(skip).limit(limit)

    result = await db.execute(query)
    items = result.scalars().all()

    return {
        "items": items,
        "total": total,
        "skip": skip,
        "limit": limit
    }

@router.get("/sitemap", response_model=list[SitemapJob])
@limiter.limit("20/minute")
async def sitemap_jobs(request: Request, db: AsyncSession = Depends(get_db)):
    """Id, título, empresa e data de todas as vagas ativas, para o sitemap.

    Uma consulta só: paginar /jobs de 100 em 100 estourava o rate limit do IP do frontend
    (60/min) com alguns milhares de vagas e deixava o sitemap incompleto.
    """
    result = await db.execute(
        select(Job.id, Job.title, Job.company, Job.posted_at)
        .where(Job.is_active == True)
        .order_by(Job.posted_at.desc().nulls_last())
    )
    # Título e empresa montam o slug da URL (/vagas/<slug>-<uuid>)
    return [
        {"id": job_id, "title": title, "company": company, "posted_at": posted_at}
        for job_id, title, company, posted_at in result.all()
    ]


@router.get("/course-facets", response_model=list[CourseFacet])
@limiter.limit("60/minute")
async def course_facets(request: Request, db: AsyncSession = Depends(get_db)):
    """Vagas ativas por curso, local e modalidade (landing pages /estagio/<curso>).

    Uma consulta só sobre jobs.courses (calculado na ingestão); uma vaga pode contar em mais de um curso.
    """
    result = await db.execute(
        select(Job.courses, Job.location, Job.modality, func.count())
        .where(Job.is_active == True, Job.courses.isnot(None))
        .group_by(Job.courses, Job.location, Job.modality)
    )
    counts: dict[tuple[str, str | None, str], int] = {}
    for courses, location, modality, count in result.all():
        modality_value = modality.value if hasattr(modality, "value") else str(modality)
        for slug in decode_courses(courses):
            if slug in COURSES:
                key = (slug, location, modality_value)
                counts[key] = counts.get(key, 0) + count
    return [
        {"course": slug, "name": COURSES[slug][0], "location": location, "modality": modality, "count": count}
        for (slug, location, modality), count in counts.items()
    ]


@router.get("/companies", response_model=list[CompanyCount])
@limiter.limit("60/minute")
async def list_companies(request: Request, db: AsyncSession = Depends(get_db)):
    """Vagas ativas por empresa (nome como vem da fonte). Base das páginas /empresa/<slug>."""
    result = await db.execute(
        select(Job.company, func.count())
        .where(Job.is_active == True)
        .group_by(Job.company)
        .order_by(func.count().desc())
    )
    return [{"company": name, "count": count} for name, count in result.all()]


@router.get("/facets", response_model=JobFacetsResponse)
@limiter.limit("60/minute")
async def job_facets(request: Request, db: AsyncSession = Depends(get_db)):
    """Contagem de vagas ativas por área, local e modalidade.

    Base das landing pages (/estagio/ti/sao-paulo-sp): o frontend só gera as combinações
    com vagas suficientes, sem uma consulta por página.
    """
    result = await db.execute(
        select(Job.area, Job.location, Job.modality, func.count())
        .where(Job.is_active == True)
        .group_by(Job.area, Job.location, Job.modality)
    )
    items = [
        {
            "area": area.value if hasattr(area, "value") else str(area),
            "location": location,
            "modality": modality.value if hasattr(modality, "value") else str(modality),
            "count": count,
        }
        for area, location, modality, count in result.all()
    ]
    return {"items": items, "total": sum(i["count"] for i in items)}


@router.get("/locations", response_model=list[str])
@limiter.limit("60/minute")
async def list_locations(
    request: Request,
    q: Optional[str] = None,
    limit: int = Query(10, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
):
    """Retorna lista de cidades distintas das vagas ativas para autocomplete."""
    query = (
        select(Job.location)
        .where(Job.is_active == True, Job.location.isnot(None), Job.location != "")
        .distinct()
    )
    if q:
        safe_q = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        if db.bind and db.bind.dialect.name == "postgresql":
            query = query.where(
                func.unaccent(Job.location).ilike(func.unaccent(f"%{safe_q}%"))
            )
        else:
            query = query.where(Job.location.ilike(f"%{safe_q}%", escape="\\"))
    query = query.order_by(Job.location).limit(limit)
    result = await db.execute(query)
    return [row[0] for row in result.fetchall()]


@router.get("/platforms", response_model=list[PlatformResponse])
@limiter.limit("60/minute")
async def list_platforms(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Agrega vagas ativas por plataforma, normaliza nomes e retorna contagem.

    Exemplo: agrupa bmw.gupy.io / bauducco.gupy.io sob slug 'gupy' / name 'Gupy'.
    A tabela Source contém N entradas individuais por subdomínio, então aqui
    aplicamos normalização para entregar ao filtro do frontend uma lista limpa.
    """
    stmt = (
        select(Source.name, func.count(Job.id).label("count"))
        .join(Job, Job.source_uuid == Source.id)
        .where(Job.is_active == True)
        .group_by(Source.name)
    )
    rows = (await db.execute(stmt)).all()

    # Agrega contagens por plataforma normalizada e ordena por count desc.
    aggregated: dict[tuple[str, str], int] = {}
    for source_name, count in rows:
        slug, friendly = _normalize_platform(source_name)
        key = (slug, friendly)
        aggregated[key] = aggregated.get(key, 0) + int(count)

    return [
        PlatformResponse(slug=key[0], name=key[1], count=cnt)
        for key, cnt in sorted(aggregated.items(), key=lambda x: (-x[1], x[0][1]))
    ]


@router.get("/{job_id}", response_model=JobResponse)
async def get_job(
    job_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    job = await db.scalar(select(Job).options(joinedload(Job.source)).where(Job.id == job_id))
    
    if not job:
        raise HTTPException(status_code=404, detail="Vaga não encontrada")
        
    return job

@router.patch("/{job_id}", response_model=JobResponse, dependencies=[Depends(verify_admin_key)])
async def update_job(
    job_id: UUID,
    payload: JobUpdate,
    db: AsyncSession = Depends(get_db)
):
    job = await db.scalar(select(Job).options(joinedload(Job.source)).where(Job.id == job_id))

    if not job:
        raise HTTPException(status_code=404, detail="Vaga não encontrada")

    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(job, field, value)

    await db.commit()
    await db.refresh(job)
    return job

@router.delete("/{job_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(verify_admin_key)])
async def delete_job(
    job_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    job = await db.scalar(select(Job).where(Job.id == job_id))

    if not job:
        raise HTTPException(status_code=404, detail="Vaga não encontrada")

    job.is_active = False
    job.status = JobStatus.CLOSED
    job.closed_at = datetime.now(timezone.utc)
    await db.commit()


@router.post("/{job_id}/click", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit("30/minute")
async def register_click(
    request: Request,
    job_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    job = await db.scalar(select(Job).where(Job.id == job_id, Job.is_active == True))
    if not job:
        raise HTTPException(status_code=404, detail="Vaga não encontrada")

    referrer = (request.headers.get("referer") or "")[:255]
    click = JobClick(job_id=job.id, referrer=referrer)
    db.add(click)
    await db.commit()

