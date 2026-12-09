"""Polite fetching with robots.txt checks, raw-byte storage, and sha256 hashing."""

from __future__ import annotations

import hashlib
import json
import ssl
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path

USER_AGENT = "EquityEngineResearch/0.1 (academic project)"
MIN_DELAY_SECONDS = 1.0
TIMEOUT_SECONDS = 120
DATA_ROOT = Path(__file__).resolve().parents[4] / "data"
RAW_DIR = DATA_ROOT / "raw"
NORMALIZED_DIR = DATA_ROOT / "normalized"
MANIFEST_DIR = DATA_ROOT / "manifests"
FETCH_META = "fetch.json"

_last_request_at: dict[str, float] = {}


class IngestError(RuntimeError):
    """Raised when a source cannot be fetched or parsed; never swallowed."""


@dataclass(frozen=True)
class RawFetch:
    source_id: str
    source_url: str
    final_url: str | None
    retrieved_at: str | None
    http_status: int | None
    content_type: str | None
    size: int | None
    sha256: str | None
    robots_allowed: bool | None
    robots_note: str
    raw_file: str | None
    error: str | None
    body: bytes | None

    @property
    def ok(self) -> bool:
        return self.error is None and self.body is not None


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def quote_url(url: str) -> str:
    """Percent-encode unsafe path characters (spaces broke earlier attempts)."""
    parts = urllib.parse.urlsplit(url)
    path = urllib.parse.quote(urllib.parse.unquote(parts.path), safe="/%:@")
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, path, parts.query, ""))


def strip_query(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def _polite_wait(host: str, delay: float) -> None:
    wait = _last_request_at.get(host, 0.0) + delay - time.monotonic()
    if wait > 0:
        time.sleep(wait)
    _last_request_at[host] = time.monotonic()


def _open_curl(url: str) -> tuple[int, str | None, str, bytes]:
    """Fallback for hosts with an incomplete TLS chain: curl still verifies certificates."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "body"
        proc = subprocess.run(  # noqa: S603
            ["curl", "-sS", "-L", "--max-time", str(TIMEOUT_SECONDS), "-A", USER_AGENT,
             "-o", str(out), "-w", "%{http_code}\n%{content_type}\n%{url_effective}", url],
            capture_output=True, text=True, check=False,
        )
        if proc.returncode != 0:
            raise OSError(f"curl failed ({proc.returncode}): {proc.stderr.strip()}")
        status, content_type, final_url = (proc.stdout.split("\n") + ["", ""])[:3]
        body = out.read_bytes() if out.exists() else b""
        return int(status), content_type or None, final_url, body


def _open(url: str) -> tuple[int, str | None, str, bytes]:
    """GET url. HTTP error statuses are returned, not raised; network failures raise OSError."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310
            return (
                response.status,
                response.headers.get("Content-Type"),
                response.geturl(),
                response.read(),
            )
    except urllib.error.HTTPError as exc:
        return exc.code, exc.headers.get("Content-Type"), url, exc.read()
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, ssl.SSLCertVerificationError):
            return _open_curl(url)
        raise


@lru_cache(maxsize=None)
def _robots_for(origin: str) -> tuple[urllib.robotparser.RobotFileParser | None, str]:
    """Fetch robots.txt with our own UA. 404 means allowed; other failures mean disallowed."""
    parser = urllib.robotparser.RobotFileParser()
    _polite_wait(urllib.parse.urlsplit(origin).netloc, MIN_DELAY_SECONDS)
    try:
        status, _, _, body = _open(origin + "/robots.txt")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        parser.disallow_all = True
        return parser, f"robots.txt unreachable: {exc} (treated as disallowed)"
    if status == 404:
        return None, "robots.txt returned 404 (no rules; treated as allowed)"
    if status != 200:
        parser.disallow_all = True
        return parser, f"robots.txt returned HTTP {status} (treated as disallowed)"
    text = body.decode("utf-8", errors="replace")
    if text.lstrip().lower().startswith(("<!doctype", "<html")):
        return None, "robots.txt location served an HTML page (no rules; treated as allowed)"
    parser.parse(text.splitlines())
    return parser, "robots.txt parsed with project User-Agent"


def check_robots(url: str) -> tuple[bool, str, float]:
    """Return (allowed, note, delay_seconds) for fetching url with our User-Agent."""
    parts = urllib.parse.urlsplit(url)
    parser, note = _robots_for(f"{parts.scheme}://{parts.netloc}")
    if parser is None:
        return True, note, MIN_DELAY_SECONDS
    allowed = parser.can_fetch(USER_AGENT, url)
    crawl = parser.crawl_delay(USER_AGENT)
    delay = max(MIN_DELAY_SECONDS, float(crawl)) if crawl else MIN_DELAY_SECONDS
    return allowed, note, delay


def _meta_path(source_id: str, meta_name: str = FETCH_META) -> Path:
    return RAW_DIR / source_id / meta_name


def _failed(source_id: str, url: str, error: str, **extra: object) -> RawFetch:
    base: dict[str, object] = {
        "source_id": source_id,
        "source_url": url,
        "final_url": None,
        "retrieved_at": None,
        "http_status": None,
        "content_type": None,
        "size": None,
        "sha256": None,
        "robots_allowed": None,
        "robots_note": "",
        "raw_file": None,
        "error": error,
        "body": None,
    }
    return RawFetch(**{**base, **extra})  # type: ignore[arg-type]


def _save(fetch: RawFetch, meta_name: str = FETCH_META) -> None:
    folder = RAW_DIR / fetch.source_id
    folder.mkdir(parents=True, exist_ok=True)
    meta = {k: v for k, v in fetch.__dict__.items() if k != "body"}
    if fetch.body is not None and fetch.raw_file:
        (DATA_ROOT.parent / fetch.raw_file).write_bytes(fetch.body)
    _meta_path(fetch.source_id, meta_name).write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n")


def load_offline(source_id: str, url: str, meta_name: str = FETCH_META) -> RawFetch:
    """Reuse previously downloaded raw bytes and their stored fetch metadata."""
    path = _meta_path(source_id, meta_name)
    if not path.exists():
        return _failed(source_id, url, "offline mode: no stored fetch metadata")
    meta = json.loads(path.read_text())
    body = None
    if meta.get("raw_file"):
        raw_path = DATA_ROOT.parent / meta["raw_file"]
        if not raw_path.exists():
            return _failed(source_id, url, f"offline mode: raw file missing: {raw_path}")
        body = raw_path.read_bytes()
        if sha256_hex(body) != meta["sha256"]:
            raise IngestError(f"raw file hash mismatch for {source_id}")
    return RawFetch(body=body, **meta)


def acquire(
    source_id: str, url: str, filename: str, offline: bool, meta_name: str = FETCH_META
) -> RawFetch:
    """Download (or reuse) the raw bytes for one source. Failures are returned, not raised.

    meta_name lets one source_id hold several raw parts, each with its own fetch metadata file.
    """
    if offline:
        return load_offline(source_id, url, meta_name)
    request_url = quote_url(url)
    allowed, robots_note, delay = check_robots(request_url)
    if not allowed:
        result = _failed(
            source_id,
            url,
            "robots.txt disallows this URL for our User-Agent",
            robots_allowed=False,
            robots_note=robots_note,
        )
        _save(result, meta_name)
        return result
    _polite_wait(urllib.parse.urlsplit(request_url).netloc, delay)
    retrieved_at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        status, content_type, final_url, body = _open(request_url)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        result = _failed(
            source_id,
            url,
            f"fetch failed: {exc}",
            retrieved_at=retrieved_at,
            robots_allowed=True,
            robots_note=robots_note,
        )
        _save(result, meta_name)
        return result
    if status != 200:
        result = _failed(
            source_id,
            url,
            f"HTTP {status}",
            http_status=status,
            retrieved_at=retrieved_at,
            content_type=content_type,
            robots_allowed=True,
            robots_note=robots_note,
        )
        _save(result, meta_name)
        return result
    raw_file = f"data/raw/{source_id}/{filename}"
    result = RawFetch(
        source_id=source_id,
        source_url=url,
        final_url=strip_query(final_url),
        retrieved_at=retrieved_at,
        http_status=status,
        content_type=content_type,
        size=len(body),
        sha256=sha256_hex(body),
        robots_allowed=True,
        robots_note=robots_note,
        raw_file=raw_file,
        error=None,
        body=body,
    )
    _save(result, meta_name)
    return result
