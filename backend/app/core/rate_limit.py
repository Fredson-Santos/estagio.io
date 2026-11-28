import ipaddress

from slowapi import Limiter
from slowapi.util import get_remote_address
from starlette.requests import Request


def _is_internal(host: str) -> bool:
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return ip.is_private or ip.is_loopback


def client_ip_key(request: Request) -> str:
    """Chave do rate limit: IP do visitante.

    O frontend (SSR) chama o backend pela rede interna do Docker e repassa o IP
    real em X-Forwarded-For. O cabeçalho só é aceito quando a conexão vem de um
    endereço interno; um cliente externo não consegue forjar outro IP.
    """
    peer = get_remote_address(request)
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded and _is_internal(peer):
        candidate = forwarded.split(",")[0].strip()
        try:
            ipaddress.ip_address(candidate)
            return candidate
        except ValueError:
            pass
    return peer


limiter = Limiter(key_func=client_ip_key, default_limits=["120/minute"])
