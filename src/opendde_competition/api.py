import hashlib
import os
import re
import ssl
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from .codec import dumps, loads


class ApiError(Exception):
    def __init__(self, status, code=None):
        self.status, self.code = status, code
        super().__init__(f"Competition API returned HTTP {status}")


class ApiUnavailable(Exception):
    pass


class ApiClient:
    def __init__(self, url, key, *, ca_file=None, loopback_http=False, transport=None, retries=3):
        parsed = urlsplit(url)
        local = parsed.hostname in {"127.0.0.1", "::1", "localhost"}
        if (
            not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
            or (
                parsed.scheme != "https"
                and not (loopback_http and local and parsed.scheme == "http")
            )
        ):
            raise ValueError("Use an HTTPS API origin without embedded credentials or a path")
        if not isinstance(key, str) or not key or any(ord(c) < 33 or ord(c) > 126 for c in key):
            raise ValueError("Invalid API key")
        if not 1 <= retries <= 10:
            raise ValueError("Bound API retry attempts")
        self.retries = retries
        self.session = httpx.Client(
            base_url=url.rstrip("/"),
            headers={"Authorization": "Bearer " + key},
            verify=ssl.create_default_context(cafile=ca_file),
            timeout=httpx.Timeout(15, connect=5),
            follow_redirects=False,
            trust_env=False,
            transport=transport,
        )

    def close(self):
        self.session.close()

    @staticmethod
    def _path(path):
        if not re.fullmatch(r"/v1/[a-zA-Z0-9/_-]+", path) or "//" in path:
            raise ValueError("API requests must stay inside the configured origin")

    @staticmethod
    def _status(response, body=b""):
        if 200 <= response.status_code < 300:
            return
        if response.status_code in {429, 502, 503, 504}:
            raise ApiUnavailable("Competition API is temporarily unavailable")
        try:
            value = loads(body)
            code = value.get("code") if isinstance(value, dict) else None
        except (ValueError, UnicodeError):
            code = None
        raise ApiError(response.status_code, code)

    def _retry(self, action):
        for attempt in range(self.retries):
            try:
                return action()
            except (httpx.TransportError, ApiUnavailable) as error:
                if attempt + 1 == self.retries:
                    raise ApiUnavailable(
                        "Competition API request could not be completed"
                    ) from error
                time.sleep(min(0.2 * 2**attempt, 2))

    def request(self, method, path, value=None, *, headers=None, retry=True, timeout=15):
        self._path(path)
        limit = (8 if re.fullmatch(r"/v1/pools(?:/[0-9a-f]{64})?", path) else 2) * 1024**2
        content = dumps(value) if value is not None else None
        if content is not None and len(content) > limit:
            raise ValueError("API JSON request exceeds limit")

        def send():
            with self.session.stream(
                method,
                path,
                content=content,
                headers={"Content-Type": "application/json"} | (headers or {}),
                timeout=timeout,
            ) as response:
                body = bytearray()
                for chunk in response.iter_bytes():
                    body.extend(chunk)
                    if len(body) > limit:
                        raise ValueError("API JSON response exceeds limit")
                self._status(response, body)
                return loads(body)

        return self._retry(send) if retry else send()

    @staticmethod
    def _assigned(job):
        if job is None:
            return {}, {}
        return {"attempt": job["attempt"]}, {"X-Lease-Token": job["token"]}

    def upload(self, path: Path, kind, job=None):
        with path.open("rb") as stream:
            sha = hashlib.file_digest(stream, "sha256").hexdigest()
        size = path.stat().st_size
        params, headers = self._assigned(job)

        def send():
            with (
                path.open("rb") as stream,
                self.session.stream(
                    "PUT",
                    f"/v1/artifacts/{sha}",
                    params=params | {"kind": kind},
                    headers=headers | {"Content-Length": str(size)},
                    content=stream,
                ) as response,
            ):
                body = bytearray()
                for chunk in response.iter_bytes():
                    body.extend(chunk)
                    if len(body) > 65536:
                        raise ValueError("Artifact receipt exceeds limit")
                self._status(response, body)
                result = loads(body)
                if result.get("sha256") != sha or result.get("size_bytes") != size:
                    raise ValueError("API did not confirm the uploaded artifact identity")
                return sha

        return self._retry(send)

    def download(self, sha, destination: Path, job=None, maximum_bytes=256 * 1024**2):
        if not re.fullmatch(r"[0-9a-f]{64}", sha):
            raise ValueError("Invalid artifact digest")
        params, headers = self._assigned(job)
        destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)

        def receive():
            fd, temporary = tempfile.mkstemp(dir=destination.parent)
            try:
                with (
                    os.fdopen(fd, "wb") as output,
                    self.session.stream(
                        "GET",
                        f"/v1/artifacts/{sha}",
                        params=params,
                        headers=headers,
                    ) as response,
                ):
                    self._status(response)
                    size = int(response.headers.get("Content-Length", "-1"))
                    if (
                        not 0 <= size <= maximum_bytes
                        or response.headers.get("X-Content-SHA256") != sha
                    ):
                        raise ValueError("Invalid artifact transfer headers")
                    total, hasher = 0, hashlib.sha256()
                    for chunk in response.iter_bytes():
                        total += len(chunk)
                        if total > size:
                            raise ValueError("Artifact transfer exceeds declared size")
                        hasher.update(chunk)
                        output.write(chunk)
                    if total != size or hasher.hexdigest() != sha:
                        raise ValueError("Artifact failed integrity verification")
                    output.flush()
                    os.fsync(output.fileno())
                os.replace(temporary, destination)
                directory = os.open(destination.parent, os.O_RDONLY)
                try:
                    os.fsync(directory)
                finally:
                    os.close(directory)
                return destination
            finally:
                Path(temporary).unlink(missing_ok=True)

        return self._retry(receive)
