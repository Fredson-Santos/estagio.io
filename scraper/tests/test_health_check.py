import pytest
from unittest.mock import patch, MagicMock
import httpx
from src.services.health_check import check_expired_urls


@pytest.mark.asyncio
async def test_check_expired_urls_marks_404():
    mock_resp = MagicMock()
    mock_resp.status_code = 404

    with patch("httpx.AsyncClient.head", return_value=mock_resp):
        expired = await check_expired_urls(["https://vagas.example.com/job/404"])

    assert expired == ["https://vagas.example.com/job/404"]


@pytest.mark.asyncio
async def test_check_expired_urls_marks_410():
    mock_resp = MagicMock()
    mock_resp.status_code = 410

    with patch("httpx.AsyncClient.head", return_value=mock_resp):
        expired = await check_expired_urls(["https://vagas.example.com/job/410"])

    assert expired == ["https://vagas.example.com/job/410"]


@pytest.mark.asyncio
async def test_check_expired_urls_ignores_timeout():
    with patch("httpx.AsyncClient.head", side_effect=httpx.TimeoutException("Timeout")):
        expired = await check_expired_urls(["https://vagas.example.com/job/timeout"])

    assert expired == []


@pytest.mark.asyncio
async def test_check_expired_urls_marks_redirect_to_different_domain():
    mock_resp = MagicMock()
    mock_resp.status_code = 302
    mock_resp.headers = {"location": "https://otherdomain.com/expired"}

    with patch("httpx.AsyncClient.head", return_value=mock_resp):
        expired = await check_expired_urls(["https://vagas.example.com/job/302"])

    assert expired == ["https://vagas.example.com/job/302"]


# --- Gupy: estado da vaga vem do __NEXT_DATA__, não do status HTTP ---------------

from src.services.health_check import gupy_job_status


def _gupy_html(status: str) -> str:
    return (
        '<html><script id="__NEXT_DATA__" type="application/json">'
        '{"props":{"pageProps":{"job":{"id":1,"status":"' + status + '"}}}}'
        "</script></html>"
    )


def _resp(status_code: int, text: str = "", headers: dict | None = None):
    r = MagicMock()
    r.status_code = status_code
    r.text = text
    r.headers = headers or {}
    return r


def test_gupy_job_status_parses_next_data():
    assert gupy_job_status(_gupy_html("frozen")) == "frozen"
    assert gupy_job_status(_gupy_html("published")) == "published"
    assert gupy_job_status("<html>sem dados</html>") is None
    assert gupy_job_status('<script id="__NEXT_DATA__">{quebrado</script>') is None


@pytest.mark.asyncio
async def test_gupy_frozen_job_is_expired():
    url = "https://acme.gupy.io/job/abc"
    with patch("httpx.AsyncClient.get", return_value=_resp(200, _gupy_html("frozen"))) as get,          patch("httpx.AsyncClient.head") as head:
        assert await check_expired_urls([url]) == [url]
    get.assert_called_once()
    head.assert_not_called()


@pytest.mark.asyncio
async def test_gupy_published_job_is_kept():
    with patch("httpx.AsyncClient.get", return_value=_resp(200, _gupy_html("published"))):
        assert await check_expired_urls(["https://acme.gupy.io/job/abc"]) == []


@pytest.mark.asyncio
async def test_gupy_page_without_status_is_kept():
    with patch("httpx.AsyncClient.get", return_value=_resp(200, "<html></html>")):
        assert await check_expired_urls(["https://acme.gupy.io/job/abc"]) == []


@pytest.mark.asyncio
async def test_gupy_404_is_expired():
    url = "https://acme.gupy.io/job/abc"
    with patch("httpx.AsyncClient.get", return_value=_resp(404)):
        assert await check_expired_urls([url]) == [url]


@pytest.mark.asyncio
async def test_403_is_not_treated_as_expired():
    """403 costuma ser WAF/bloqueio de bot: não pode fechar vagas válidas."""
    with patch("httpx.AsyncClient.head", return_value=_resp(403)):
        assert await check_expired_urls(["https://vagas.example.com/job/1"]) == []


@pytest.mark.asyncio
async def test_same_domain_redirect_is_kept():
    resp = _resp(302, headers={"location": "https://vagas.example.com/login"})
    with patch("httpx.AsyncClient.head", return_value=resp):
        assert await check_expired_urls(["https://vagas.example.com/job/1"]) == []
