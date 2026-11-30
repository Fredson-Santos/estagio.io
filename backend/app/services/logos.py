"""Regras dos logos hospedados pelo site (mesmas do scraper)."""

MAX_LOGO_BYTES = 256 * 1024
LOGO_PATH_PREFIX = "/logos/"

# SVG fica de fora: servido pelo nosso domínio, poderia executar script
EXTENSIONS = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/webp": "webp",
    "image/gif": "gif",
}


def sniff_image_type(data: bytes) -> str | None:
    """Tipo real pela assinatura do arquivo."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    return None
