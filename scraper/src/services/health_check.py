import asyncio
import json
import logging
import re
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


def _redirects_to_other_domain(url: str, resp: httpx.Response) -> bool:
    if resp.status_code not in _REDIRECT_STATUS:
        return False
    target = resp.headers.get("location", "")
    target_domain = urlparse(target).netloc
    return bool(target_domain) and target_domain != urlparse(url).netloc


async def _check_single_url(client: httpx.AsyncClient, url: str) -> str | None:
    try:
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
