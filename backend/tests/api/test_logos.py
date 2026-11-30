import base64
import hashlib
from datetime import datetime, timezone

from sqlalchemy import select

from app.db.models import Job

# Menor PNG válido (1x1)
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)
PNG_HASH = hashlib.sha256(PNG).hexdigest()[:32]


def _logo_item(data: bytes = PNG, **overrides) -> dict:
    item = {
        "hash": hashlib.sha256(data).hexdigest()[:32],
        "content_type": "image/png",
        "data_base64": base64.b64encode(data).decode(),
    }
    item.update(overrides)
    return item


async def test_ingest_logos_requires_admin_key(client):
    response = await client.post("/api/v1/ingest/logos", json={"items": []})
    assert response.status_code == 401


async def test_ingest_and_serve_logo(client, admin_headers):
    response = await client.post("/api/v1/ingest/logos", json={"items": [_logo_item()]}, headers=admin_headers)
    assert response.json() == {"stored": 1, "existing": 0, "errors": []}

    again = await client.post("/api/v1/ingest/logos", json={"items": [_logo_item()]}, headers=admin_headers)
    assert again.json()["existing"] == 1

    logo = await client.get(f"/api/v1/logos/{PNG_HASH}.png")
    assert logo.status_code == 200
    assert logo.content == PNG
    assert logo.headers["content-type"] == "image/png"
    assert "immutable" in logo.headers["cache-control"]
    assert logo.headers["x-content-type-options"] == "nosniff"


async def test_logo_with_wrong_extension_or_unknown_hash_is_404(client, admin_headers):
    await client.post("/api/v1/ingest/logos", json={"items": [_logo_item()]}, headers=admin_headers)
    assert (await client.get(f"/api/v1/logos/{PNG_HASH}.jpg")).status_code == 404
    assert (await client.get(f"/api/v1/logos/{'0' * 32}.png")).status_code == 404
    assert (await client.get("/api/v1/logos/..%2Fsecret.png")).status_code == 404


async def test_ingest_logos_rejects_non_images_and_bad_hash(client, admin_headers):
    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    response = await client.post(
        "/api/v1/ingest/logos",
        json={"items": [
            _logo_item(svg, content_type="image/png"),
            _logo_item(hash="f" * 32),
            _logo_item(content_type="image/jpeg"),
        ]},
        headers=admin_headers,
    )
    data = response.json()
    assert data["stored"] == 0
    assert len(data["errors"]) == 3


async def test_duplicate_job_gets_hosted_logo(client, admin_headers, db_session):
    item = {
        "title": "Estagio Comercial",
        "company": "ACME",
        "location": "Salvador, BA",
        "modality": "ONSITE",
        "area": "NEGOCIOS",
        "description": "Descricao",
        "company_logo": "https://bucket.s3/logo.jpg?X-Amz-Expires=900",
        "source_url": "https://candidatos.abler.com.br/vagas/1",
        "source_id": "1",
        "posted_at": datetime.now(timezone.utc).isoformat(),
        "source_name": "Abler",
    }
    await client.post("/api/v1/ingest", json={"items": [item]}, headers=admin_headers)

    hosted = {**item, "company_logo": f"/logos/{PNG_HASH}.png"}
    response = await client.post("/api/v1/ingest", json={"items": [hosted]}, headers=admin_headers)
    assert response.json()["duplicated"] == 1

    job = await db_session.scalar(select(Job).where(Job.source_url == item["source_url"]))
    await db_session.refresh(job)
    assert job.company_logo == f"/logos/{PNG_HASH}.png"

    # Um link externo novo não sobrescreve o logo existente
    external = {**item, "company_logo": "https://outro.cdn/logo.png"}
    await client.post("/api/v1/ingest", json={"items": [external]}, headers=admin_headers)
    await db_session.refresh(job)
    assert job.company_logo == f"/logos/{PNG_HASH}.png"
