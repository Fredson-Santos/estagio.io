import re

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limit import limiter
from app.db.database import get_db
from app.db.models import CompanyLogo
from app.services.logos import EXTENSIONS

router = APIRouter()

_FILE_RE = re.compile(r"^([0-9a-f]{32})\.(png|jpg|webp|gif)$")


@router.get("/{filename}")
@limiter.limit("600/minute")
async def get_logo(request: Request, filename: str, db: AsyncSession = Depends(get_db)):
    """Logo hospedado. O nome é o hash do conteúdo, então o arquivo nunca muda: cache permanente."""
    match = _FILE_RE.match(filename)
    if not match:
        raise HTTPException(status_code=404)
    logo = await db.get(CompanyLogo, match.group(1))
    if logo is None or EXTENSIONS.get(logo.content_type) != match.group(2):
        raise HTTPException(status_code=404)
    return Response(
        content=logo.data,
        media_type=logo.content_type,
        headers={
            "Cache-Control": "public, max-age=31536000, immutable",
            "X-Content-Type-Options": "nosniff",
        },
    )
