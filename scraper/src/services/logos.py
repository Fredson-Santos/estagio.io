"""Download de logos de empresas para hospedagem própria.

Algumas fontes entregam o logo como link temporário (a Abler usa URLs S3 assinadas que
expiram em 15 minutos). Esses logos são baixados na coleta, identificados pelo hash do
conteúdo e servidos pelo próprio site em /logos/<hash>.<ext>.
"""
import hashlib
import logging
from dataclasses import dataclass

import httpx

logger = logging.getLogger(__name__)

MAX_LOGO_BYTES = 256 * 1024
LOGO_PATH_PREFIX = "/logos/"

# SVG fica de fora: servido pelo nosso domínio, poderia executar script
_EXTENSIONS = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/webp": "webp",
    "image/gif": "gif",
}


@dataclass(frozen=True)
class LogoFile:
    hash: str
    content_type: str
    data: bytes

    @property
    def path(self) -> str:
        return f"{LOGO_PATH_PREFIX}{self.hash}.{_EXTENSIONS[self.content_type]}"


def sniff_image_type(data: bytes) -> str | None:
    """Tipo real pela assinatura do arquivo (o Content-Type da origem não é confiável)."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    return None


def make_logo(data: bytes) -> LogoFile | None:
    if not data or len(data) > MAX_LOGO_BYTES:
        return None
    content_type = sniff_image_type(data)
    if content_type is None:
        return None
    return LogoFile(hashlib.sha256(data).hexdigest()[:32], content_type, data)


async def download_logo(client: httpx.AsyncClient, url: str | None) -> LogoFile | None:
    """Baixa o logo; retorna None (sem lançar) se falhar, for grande demais ou não for imagem."""
    if not url or not url.startswith(("http://", "https://")):
        return None
    try:
        async with client.stream("GET", url, timeout=10.0) as resp:
            if resp.status_code != 200:
                return None
            chunks: list[bytes] = []
            size = 0
            async for chunk in resp.aiter_bytes():
                size += len(chunk)
                if size > MAX_LOGO_BYTES:
                    return None
                chunks.append(chunk)
    except httpx.HTTPError as exc:
        logger.info("Logo não baixado (%s): %s", url.split("?")[0], exc)
        return None
    return make_logo(b"".join(chunks))
