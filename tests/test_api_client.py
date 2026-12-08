import hashlib

import httpx
import pytest

from opendde_competition.api import ApiClient, ApiError, ApiUnavailable


def test_client_rejects_unsafe_origins_and_paths():
    for url in (
        "http://service.example",
        "https://user:pass@example.com",
        "https://example.com/path",
        "https://example.com?key=value",
    ):
        with pytest.raises(ValueError):
            ApiClient(url, "private-key")
    client = ApiClient("https://example.com", "private-key")
    try:
        for path in (
            "https://other.example",
            "//other.example/v1/state",
            "/v1/../outside",
            "/v1/state?redirect=1",
        ):
            with pytest.raises(ValueError):
                client.request("GET", path)
    finally:
        client.close()


def test_pool_metadata_limit_does_not_relax_other_requests():
    body = {"large": "x" * (3 * 1024**2)}
    client = ApiClient(
        "https://example.com",
        "key",
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                200, json={"saved": True} if request.method == "POST" else body
            )
        ),
    )
    try:
        assert client.request("POST", "/v1/pools", body) == {"saved": True}
        with pytest.raises(ValueError, match="request exceeds"):
            client.request("POST", "/v1/contracts", body)
        with pytest.raises(ValueError, match="response exceeds"):
            client.request("GET", "/v1/state")
        with pytest.raises(ValueError, match="request exceeds"):
            client.request("POST", "/v1/pools", {"large": "x" * (9 * 1024**2)})
    finally:
        client.close()


def test_client_does_not_follow_redirect_or_leak_key():
    seen = []

    def handle(request):
        seen.append(request)
        return httpx.Response(307, headers={"Location": "https://elsewhere.example"})

    client = ApiClient("https://example.com", "private-key", transport=httpx.MockTransport(handle))
    with pytest.raises(ApiError) as error:
        client.request("GET", "/v1/state")
    client.close()
    assert error.value.status == 307 and len(seen) == 1
    assert "private-key" not in str(error.value)


def test_lost_response_retries_identical_request():
    seen = []

    def handle(request):
        seen.append(request.read())
        if len(seen) == 1:
            raise httpx.ReadError("response lost")
        return httpx.Response(200, json={"id": "saved"})

    client = ApiClient("https://example.com", "key", transport=httpx.MockTransport(handle))
    assert client.request("POST", "/v1/claims", {"request_id": "fixed", "token": "fixed"}) == {
        "id": "saved"
    }
    client.close()
    assert seen[0] == seen[1]


def test_pending_draw_is_distinct_from_outage():
    client = ApiClient(
        "https://example.com",
        "key",
        transport=httpx.MockTransport(
            lambda _: httpx.Response(409, json={"code": "beacon_pending"})
        ),
    )
    with pytest.raises(ApiError) as error:
        client.request("POST", "/v1/attempts/id/draw/reveal", {"token": "fixed"})
    client.close()
    assert error.value.code == "beacon_pending"
    client = ApiClient(
        "https://example.com",
        "key",
        retries=1,
        transport=httpx.MockTransport(lambda _: httpx.Response(503)),
    )
    with pytest.raises(ApiUnavailable):
        client.request("GET", "/v1/state")
    client.close()


def test_artifact_download_is_atomic_and_checksum_verified(tmp_path):
    raw = b"validated artifact"
    sha = hashlib.sha256(raw).hexdigest()
    headers = {"Content-Length": str(len(raw)), "X-Content-SHA256": sha}
    for body in (raw, raw[::-1]):
        client = ApiClient(
            "https://example.com",
            "key",
            transport=httpx.MockTransport(
                lambda _, body=body: httpx.Response(200, content=body, headers=headers)
            ),
        )
        path = tmp_path / "download"
        path.unlink(missing_ok=True)
        if body == raw:
            assert client.download(sha, path).read_bytes() == raw
        else:
            with pytest.raises(ValueError):
                client.download(sha, path)
            assert not path.exists() and not list(tmp_path.iterdir())
        client.close()


def test_upload_reopens_file_after_outage(tmp_path):
    path = tmp_path / "artifact"
    path.write_bytes(b"artifact body")
    seen = []

    def handle(request):
        body = request.read()
        seen.append(body)
        if len(seen) == 1:
            return httpx.Response(503)
        return httpx.Response(
            200, json={"sha256": hashlib.sha256(body).hexdigest(), "size_bytes": len(body)}
        )

    client = ApiClient("https://example.com", "key", transport=httpx.MockTransport(handle))
    assert client.upload(path, "package") == hashlib.sha256(path.read_bytes()).hexdigest()
    client.close()
    assert seen == [path.read_bytes()] * 2
