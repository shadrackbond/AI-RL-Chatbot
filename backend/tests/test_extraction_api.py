"""Browser upload preview boundaries and end-to-end parser responses."""

import base64
import hashlib
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.extraction import api as preview_api
from app.main import create_app

ORIGIN = "http://localhost:3000"


@pytest.fixture
def client():
    settings = Settings(_env_file=None, extraction_preview_enabled=True, cors_origins=[ORIGIN])
    with TestClient(
        create_app(settings), base_url="http://127.0.0.1", client=("127.0.0.1", 1234)
    ) as c:
        yield c


def payload(data=b"<h1 id='themes'>Themes</h1><p>Language &amp; vision.</p>", kind="html"):
    return {
        "source": {
            "source_key": "FIXTURE-001",
            "version_label": "0.1",
            "title": "Synthetic source",
            "corpus_mode": "demo",
            "source_uri": "https://ccri.example/overview",
        },
        "input_format": kind,
        "file_base64": base64.b64encode(data).decode(),
    }


def post(client, value=None, **kwargs):
    return client.post(
        "/extraction/preview", json=value or payload(), headers={"Origin": ORIGIN}, **kwargs
    )


def test_upload_preview_extracts_text_with_identity_and_citations(client):
    response = post(client)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    report = response.json()
    assert report["status"] == "extracted"
    assert report["source"]["source_key"] == "FIXTURE-001"
    assert report["units"][0]["url"] == "https://ccri.example/overview#themes"
    assert "Language & vision." in report["units"][0]["text"]
    assert report["publication_status"] == "unpublished"


def test_parse_failure_is_returned_for_inspection_without_partial_units(client):
    response = post(client, payload(b"%PDF-broken", "pdf"))
    assert response.status_code == 200
    report = response.json()
    assert report["status"] == "failed"
    assert report["error"]["code"] == "MALFORMED_PDF"
    assert report["units"] == []
    assert report["publication_status"] == "unpublished"


def test_pdf_without_url_receives_honest_content_reference(client):
    value = payload(b"%PDF-broken", "pdf")
    value["source"]["source_uri"] = None
    response = post(client, value)
    assert response.status_code == 200
    assert response.json()["source"]["source_uri"] == (
        "urn:ccri-upload:sha256:" + hashlib.sha256(b"%PDF-broken").hexdigest()
    )


def test_feature_is_disabled_by_default():
    with TestClient(create_app(Settings(_env_file=None)), base_url="http://127.0.0.1") as c:
        response = post(c)
    assert response.status_code == 503
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(
    ("remote", "host", "origin"),
    [
        ("203.0.113.7", "127.0.0.1", ORIGIN),
        ("127.0.0.1", "public.example", ORIGIN),
        ("127.0.0.1", "127.0.0.1", "https://untrusted.example"),
        ("127.0.0.1", "127.0.0.1", None),
    ],
)
def test_upload_boundary_denies_remote_hosts_clients_and_wrong_origins(remote, host, origin):
    settings = Settings(_env_file=None, extraction_preview_enabled=True, cors_origins=[ORIGIN])
    with TestClient(create_app(settings), base_url=f"http://{host}", client=(remote, 1234)) as c:
        response = c.post(
            "/extraction/preview", json=payload(), headers={"Origin": origin} if origin else {}
        )
    assert response.status_code == 403
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(
    "change",
    [
        {"file_base64": "!not-base64!"},
        {"source": {"source_key": ""}},
    ],
)
def test_invalid_requests_do_not_echo_source_contents(client, change):
    value = payload() | change
    response = post(client, value)
    assert response.status_code == 422
    assert "file_base64" not in response.text
    assert "Language" not in response.text
    assert response.json()["detail"]["suggestion"]


def test_unsupported_format_returns_an_inspectable_failure(client):
    value = payload(b"PK\x03\x04synthetic-document", "docx")
    value["source"]["source_uri"] = None
    response = post(client, value)
    assert response.status_code == 200
    report = response.json()
    assert report["status"] == "failed" and report["units"] == []
    assert report["publication_status"] == "unpublished"
    assert report["error"]["code"] == "UNSUPPORTED_FORMAT"
    assert "Export" in report["error"]["suggestion"]


def test_binary_content_cannot_be_accepted_as_copied_text(client):
    report = post(client, payload(b"PK\x03\x04synthetic-document", "text")).json()
    assert report["error"]["code"] == "UNSUPPORTED_FORMAT"
    assert report["units"] == []


def test_html_requires_original_source_url(client):
    value = payload()
    value["source"]["source_uri"] = None
    response = post(client, value)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "URL_REQUIRED"
    assert "original HTTP(S)" in response.json()["detail"]["suggestion"]


def test_declared_and_streamed_body_limits(client, monkeypatch):
    monkeypatch.setattr(preview_api, "MAX_REQUEST_BYTES", 16)
    assert post(client).status_code == 413
    # No Content-Length for this streaming request.
    response = client.post(
        "/extraction/preview",
        content=iter([b"x" * 10, b"x" * 10]),
        headers={"Origin": ORIGIN, "Content-Type": "application/json"},
    )
    assert response.status_code == 413


def test_decoded_file_limit(client, monkeypatch):
    monkeypatch.setattr(preview_api, "MAX_INPUT_BYTES", 4)
    assert post(client).status_code == 413


def test_json_only_and_invalid_json(client):
    assert (
        client.post("/extraction/preview", content="text", headers={"Origin": ORIGIN}).status_code
        == 415
    )
    assert (
        client.post(
            "/extraction/preview",
            content=b"{",
            headers={"Origin": ORIGIN, "Content-Type": "application/json"},
        ).status_code
        == 422
    )


def test_upload_cors_preflight(client):
    response = client.options(
        "/extraction/preview",
        headers={
            "Origin": ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ORIGIN


def test_only_one_active_preview_is_allowed(client, monkeypatch):
    entered, release = Event(), Event()
    original = preview_api.preview_bytes

    def blocked(*args):
        entered.set()
        assert release.wait(5)
        return original(*args)

    monkeypatch.setattr(preview_api, "preview_bytes", blocked)
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(post, client)
        try:
            assert entered.wait(5)
            assert post(client).status_code == 429
        finally:
            release.set()
        assert pending.result(timeout=10).status_code == 200
