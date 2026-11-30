from pydantic import BaseModel, ConfigDict, model_validator
from typing import Optional, List
from datetime import datetime
from uuid import UUID

from estagio_shared.taxonomy import JobArea, JobModality, JobStatus

class JobBase(BaseModel):
    title: str
    company: str
    location: Optional[str] = None
    modality: JobModality
    area: JobArea
    description: Optional[str] = None
    salary: Optional[str] = None
    company_logo: Optional[str] = None
    source_url: str
    posted_at: Optional[datetime] = None
    source_name: Optional[str] = None

from datetime import datetime, timezone, timedelta

class JobResponse(JobBase):
    id: UUID
    scraped_at: datetime
    is_active: bool
    is_featured: bool = False
    status: JobStatus
    is_new: Optional[bool] = None
    deadline: Optional[datetime] = None
    salary_min_cents: Optional[int] = None
    salary_max_cents: Optional[int] = None
    duration_months: Optional[int] = None
    
    @model_validator(mode='after')
    def compute_is_new(self) -> 'JobResponse':
        if self.posted_at:
            now = datetime.now(timezone.utc)
            posted_at_utc = self.posted_at
            if posted_at_utc.tzinfo is None:
                posted_at_utc = posted_at_utc.replace(tzinfo=timezone.utc)
            self.is_new = (now - posted_at_utc) <= timedelta(days=3)
        else:
            self.is_new = False
        return self

    model_config = ConfigDict(from_attributes=True)

class PaginatedJobResponse(BaseModel):
    items: List[JobResponse]
    total: int
    skip: int
    limit: int

class JobUpdate(BaseModel):
    is_featured: Optional[bool] = None
    is_active: Optional[bool] = None

    model_config = ConfigDict(from_attributes=True)


class JobFacet(BaseModel):
    area: str
    location: Optional[str] = None
    modality: str
    count: int


class JobFacetsResponse(BaseModel):
    items: list[JobFacet]
    total: int


class SitemapJob(BaseModel):
    id: UUID
    title: str
    company: str
    posted_at: Optional[datetime] = None


class CompanyCount(BaseModel):
    company: str
    count: int


class CourseFacet(BaseModel):
    course: str
    name: str
    location: Optional[str] = None
    modality: str
    count: int
