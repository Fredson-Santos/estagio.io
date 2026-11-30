from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class IngestJobItem(BaseModel):
    # Fontes mandam " PagBank" e títulos com espaço no fim: aparece na tela e bagunça a ordenação
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str
    company: str
    location: Optional[str] = None
    modality: str
    area: str
    description: Optional[str] = None
    salary: Optional[str] = None
    salary_min_cents: Optional[int] = None
    salary_max_cents: Optional[int] = None
    company_logo: Optional[str] = None
    source_url: str
    source_id: str
    posted_at: Optional[datetime] = None
    source_name: Optional[str] = None

    benefits: Optional[str] = None
    requirements: Optional[str] = None
    deadline: Optional[datetime] = None
    is_pcd: bool = False
    contract_type: Optional[str] = None
    duration_months: Optional[int] = None


class IngestRequest(BaseModel):
    items: list[IngestJobItem]


class IngestResponse(BaseModel):
    inserted: int
    duplicated: int
    errors: list[str]


class ExpireRequest(BaseModel):
    expired_urls: list[str]


class ExpireResponse(BaseModel):
    expired: int


class SeenRequest(BaseModel):
    urls: list[str]


class SeenResponse(BaseModel):
    updated: int


class ExpireStaleRequest(BaseModel):
    host: str
    # Mínimo de 24h para que uma falha pontual de coleta não feche vagas
    older_than_hours: int = Field(72, ge=24)


class LogoItem(BaseModel):
    hash: str = Field(pattern=r"^[0-9a-f]{32}$")
    content_type: str
    data_base64: str = Field(max_length=400_000)


class LogoIngestRequest(BaseModel):
    items: list[LogoItem] = Field(max_length=50)


class LogoIngestResponse(BaseModel):
    stored: int
    existing: int
    errors: list[str]
