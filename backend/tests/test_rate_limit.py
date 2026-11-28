from starlette.requests import Request

from app.core.rate_limit import client_ip_key


def _request(peer: str, xff: str | None = None) -> Request:
    headers = [(b"x-forwarded-for", xff.encode())] if xff is not None else []
    return Request({"type": "http", "client": (peer, 12345), "headers": headers})


def test_uses_forwarded_ip_from_internal_peer():
    assert client_ip_key(_request("172.18.0.5", "203.0.113.7")) == "203.0.113.7"


def test_ignores_forwarded_ip_from_external_peer():
    assert client_ip_key(_request("8.8.8.8", "203.0.113.7")) == "8.8.8.8"


def test_without_header_uses_peer():
    assert client_ip_key(_request("172.18.0.5")) == "172.18.0.5"


def test_invalid_forwarded_value_falls_back_to_peer():
    assert client_ip_key(_request("10.0.0.2", "nao-e-ip")) == "10.0.0.2"


def test_distinct_visitors_get_distinct_keys():
    a = client_ip_key(_request("172.18.0.5", "203.0.113.7"))
    b = client_ip_key(_request("172.18.0.5", "203.0.113.8"))
    assert a != b
