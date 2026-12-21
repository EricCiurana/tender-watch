"""The agent's only network access: official procurement sources.

URLs are built by code. Every request, redirects included, must stay on an
allowlisted host. Standard library only.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import urljoin, urlparse

ALLOWED_HOSTS = frozenset({
    "contrataciondelsectorpublico.gob.es", "contrataciondelestado.es",  # PLACSP
    "analisi.transparenciacatalunya.cat",                               # Catalonia's open data (PSCP)
    "contractaciopublica.cat",                                          # PSCP's full notices (JSON)
    "api.ted.europa.eu",                                                # TED
})
MAX_BYTES = 30_000_000
TIMEOUT_SECONDS = 90
MAX_REDIRECTS = 5
USER_AGENT = "tender-watch (+https://github.com/EricCiurana/tender-watch)"


class SourceError(RuntimeError):
    """A source could not be read, or the request was not allowed."""


def check_host(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_HOSTS:
        raise SourceError(f"blocked: {url} is not an allowed official source")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def _request(url: str, data: bytes | None, headers: dict[str, str]) -> bytes:
    current = url
    for _ in range(MAX_REDIRECTS + 1):
        check_host(current)
        request = urllib.request.Request(current, data=data, headers={"User-Agent": USER_AGENT, **headers})
        try:
            with _OPENER.open(request, timeout=TIMEOUT_SECONDS) as response:
                body = response.read(MAX_BYTES + 1)
        except urllib.error.HTTPError as exc:
            if exc.code in (301, 302, 303, 307, 308):
                current = urljoin(current, exc.headers.get("Location", ""))
                continue
            detail = exc.read(2000).decode("utf-8", errors="replace")
            raise SourceError(f"{current} answered HTTP {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise SourceError(f"could not reach {current}: {exc}") from exc
        if len(body) > MAX_BYTES:
            raise SourceError(f"{current} is larger than {MAX_BYTES} bytes")
        return body
    raise SourceError(f"too many redirects from {url}")


def get(url: str) -> bytes:
    return _request(url, None, {})


def post_json(url: str, payload: dict[str, Any]) -> Any:
    body = _request(url, json.dumps(payload).encode("utf-8"), {"Content-Type": "application/json", "Accept": "application/json"})
    return json.loads(body.decode("utf-8"))
