import asyncio
import json
import logging
import re
from datetime import datetime, timezone
from urllib.parse import urlparse

import httpx

logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    )
}

# Status HTTP que indicam vaga removida. 403 NÃO entra: costuma ser WAF/bloqueio de bot.
_GONE_STATUS = (404, 410)
_REDIRECT_STATUS = (301, 302, 303, 307, 308)
_NEXT_DATA_RE = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)
# A página da Eureca é uma SPA (sempre 200); o estado da vaga vem da API de detalhe
_EURECA_JOB_RE = re.compile(r"^/vagas/([0-9a-fA-F-]{36})/?$")
EURECA_DETAIL_API = "https://candidate-api.eureca.me/opportunities/{opp_id}"


def _is_gupy(url: str) -> bool:
    host = urlparse(url).netloc.lower()
    return host == "gupy.io" or host.endswith(".gupy.io")


def gupy_job_status(html: str) -> str | None:
    """Lê job.status do __NEXT_DATA__ da página da vaga na Gupy ('published', 'frozen'...)."""
    match = _NEXT_DATA_RE.search(html or "")
    if not match:
        return None
    try:
        data = json.loads(match.group(1))
        job = data["props"]["pageProps"]["job"]
    except (ValueError, KeyError, TypeError):
        return None
    status = job.get("status") if isinstance(job, dict) else None
    return status if isinstance(status, str) else None


def _eureca_opportunity_id(url: str) -> str | None:
    parsed = urlparse(url)
    if parsed.netloc.lower() != "app.eureca.me":
        return None
    match = _EURECA_JOB_RE.match(parsed.path)
    return match.group(1) if match else None


def eureca_is_closed(detail: dict, now: datetime | None = None) -> bool:
    """Inscrições encerradas: endApplying no passado."""
    data = detail.get("data", detail) if isinstance(detail, dict) else {}
    end = data.get("endApplying") if isinstance(data, dict) else None
    if not isinstance(end, str) or not end:
        return False
    try:
        end_at = datetime.fromisoformat(end.replace("Z", "+00:00"))
    except ValueError:
        return False
    if end_at.tzinfo is None:
        end_at = end_at.replace(tzinfo=timezone.utc)
    return end_at < (now or datetime.now(timezone.utc))


def _redirects_to_other_domain(url: str, resp: httpx.Response) -> bool:
    if resp.status_code not in _REDIRECT_STATUS:
        return False
    target = resp.headers.get("location", "")
    target_domain = urlparse(target).netloc
    return bool(target_domain) and target_domain != urlparse(url).netloc


async def _check_single_url(client: httpx.AsyncClient, url: str) -> str | None:
    try:
        opp_id = _eureca_opportunity_id(url)
        if opp_id:
            resp = await client.get(EURECA_DETAIL_API.format(opp_id=opp_id), headers=HEADERS, timeout=10.0)
            if resp.status_code in _GONE_STATUS:
                return url
            if resp.status_code == 200 and eureca_is_closed(resp.json()):
                return url
            return None

        if _is_gupy(url):
            # A Gupy responde 200 mesmo para vaga encerrada; o estado vem no HTML.
            resp = await client.get(url, headers=HEADERS, timeout=15.0, follow_redirects=False)
        else:
            resp = await client.head(url, headers=HEADERS, timeout=10.0, follow_redirects=False)
            if resp.status_code == 405:
                resp = await client.get(url, headers=HEADERS, timeout=10.0, follow_redirects=False)

        if resp.status_code in _GONE_STATUS or _redirects_to_other_domain(url, resp):
            return url

        if _is_gupy(url) and resp.status_code == 200:
            status = gupy_job_status(resp.text)
            if status is not None and status != "published":
                return url
    except (httpx.ConnectError, httpx.TimeoutException):
        pass
    except Exception as exc:
        logger.debug("Erro ao checar URL %s: %s", url, exc)

    return None


async def check_expired_urls(urls: list[str], concurrency: int = 10) -> list[str]:
    """Verifica lista de URLs e retorna aquelas que expiraram na origem."""
    if not urls:
        return []

    semaphore = asyncio.Semaphore(concurrency)
    expired = []

    async with httpx.AsyncClient(timeout=10.0, follow_redirects=False) as client:
        async def worker(u):
            async with semaphore:
                res = await _check_single_url(client, u)
                if res:
                    expired.append(res)

        await asyncio.gather(*(worker(u) for u in urls))

    return expired
