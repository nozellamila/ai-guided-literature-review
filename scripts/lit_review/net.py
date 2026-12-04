"""HTTP and keys. Keys are read here and nowhere else, and are never printed or written to disk.

Where a key comes from, in order:
1. an environment variable (`GEMINI_API_KEY`, `OPENALEX_API_KEY`, or whatever a screener's
   settings name);
2. a `.env` file at the tool's root, one `NAME=value` per line, kept out of git;
3. nowhere: the request goes out without a key. In the Claude app this is the normal case, because
   a network secret adds the key to the request on its way out, so neither the chat nor this code
   ever sees it.
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import TOOL_VERSION

TOOL_ROOT = Path(__file__).resolve().parents[2]
USER_AGENT = f"ai-guided-literature-review/{TOOL_VERSION}"
KEY_NAME = re.compile(r"[A-Z][A-Z0-9_]*_API_KEY")


class HttpError(Exception):
    """A request failed in a way the researcher must see (bad key, quota, server down)."""

    def __init__(self, status: int | None, message: str):
        super().__init__(message)
        self.status = status


class _SameHostRedirects(urllib.request.HTTPRedirectHandler):
    """Follow a redirect only within the same host, so a key in the request never reaches another."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urllib.parse.urlsplit(newurl).hostname != urllib.parse.urlsplit(req.full_url).hostname:
            raise HttpError(code, f"The service sent the request on to another address ({newurl}); not followed.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_SameHostRedirects)


def require_key_name(name: str) -> None:
    """Refuse a name that is not an API key's, so no other setting on the computer is sent as a key."""
    if not KEY_NAME.fullmatch(name or ""):
        raise ValueError(
            f"'{name}' is not a key name. A key name is written in capitals and ends in _API_KEY, for example GEMINI_API_KEY."
        )


def read_key(name: str, env_file: Path | None = None) -> str | None:
    """The value of key `name` from the environment or a `.env` file, else None.

    `env_file` defaults to the tool's own `.env`; tests give their own, so the real reading runs.
    """
    require_key_name(name)
    value = os.environ.get(name, "").strip()
    if value:
        return value
    env = env_file or TOOL_ROOT / ".env"
    if env.is_file():
        for line in env.read_text(encoding="utf-8").splitlines():
            k, sep, v = line.strip().partition("=")
            if sep and k.strip() == name:
                v = v.strip().strip('"').strip("'")
                if v:
                    return v
    return None


def request_json(
    url: str,
    *,
    body: dict | None = None,
    bearer: str | None = None,
    timeout: int = 120,
    retries_on_429: int = 5,
    wait_on_429: float = 30.0,
    retries_on_server_error: int = 3,
    wait_on_server_error: float = 10.0,
    urlopen=_OPENER.open,
) -> tuple[dict, dict]:
    """GET (or POST when `body` is given) and parse JSON. Returns (data, response headers).

    A 429 (too many requests) is waited out and retried a few times, because free tiers limit
    requests per minute. A brief server fault (500, 502, 503, 504, or a timeout) is retried too:
    open bibliographic services have them, and one should not stop a review. Any other failure
    raises `HttpError` with the server's own message, never the key.

    `urlopen` sends the finished request; tests give a local one that sees exactly what would go out.
    """
    data = json.dumps(body).encode() if body is not None else None
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    if bearer:
        headers["Authorization"] = "Bearer " + bearer
    server_errors = 0
    for attempt in range(retries_on_429 + 1):
        while True:
            req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data else "GET")
            try:
                with urlopen(req, timeout=timeout) as resp:
                    return json.load(resp), dict(resp.headers.items())
            except urllib.error.HTTPError as e:
                message = _error_message(e)
                if e.code in (500, 502, 503, 504) and server_errors < retries_on_server_error:
                    server_errors += 1
                    time.sleep(wait_on_server_error * server_errors)
                    continue
                if e.code == 429 and attempt < retries_on_429 and "per day" not in message.lower():
                    time.sleep(float(e.headers.get("Retry-After") or wait_on_429))
                    break
                raise HttpError(e.code, f"HTTP {e.code} from {_host(url)}: {message}") from None
            except (TimeoutError, urllib.error.URLError) as e:
                reason = getattr(e, "reason", e)
                if isinstance(reason, TimeoutError) or isinstance(e, TimeoutError):
                    if server_errors < retries_on_server_error:
                        server_errors += 1
                        time.sleep(wait_on_server_error * server_errors)
                        continue
                    raise HttpError(None, f"{_host(url)} did not answer in time, {server_errors + 1} tries.") from None
                raise HttpError(None, f"Could not reach {_host(url)}: {reason}") from None
    raise AssertionError("unreachable")


def _host(url: str) -> str:
    return url.split("/")[2] if "//" in url else url


def _error_message(e: urllib.error.HTTPError) -> str:
    """The server's error text, trimmed. Google wraps it in a list, others in an object."""
    try:
        payload = json.loads(e.read())
    except ValueError:
        return e.reason or ""
    if isinstance(payload, list) and payload:
        payload = payload[0]
    if isinstance(payload, dict):
        err = payload.get("error", payload)
        if isinstance(err, dict):
            return str(err.get("message", ""))[:300]
        return str(err)[:300]
    return str(payload)[:300]
