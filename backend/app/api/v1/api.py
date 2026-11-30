from fastapi import APIRouter
from app.api.v1.endpoints import jobs, admin, ingest, logos

api_router = APIRouter()
api_router.include_router(jobs.router, prefix="/jobs", tags=["jobs"])
api_router.include_router(admin.router, prefix="/admin", tags=["admin"])
api_router.include_router(ingest.router, tags=["ingest"])
api_router.include_router(logos.router, prefix="/logos", tags=["logos"])
