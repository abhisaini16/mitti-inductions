"""Plain-HTTP Mitti client (no browser).

Login: POST https://api.safetyculture.io/auth (password grant) → bearer token, cached per account in
~/.config/cli-anything-mitti/sessions/ (0600) and reused until Mitti rejects it.
Reads use three surfaces with the same bearer token:
  * public API   https://api.safetyculture.io  (feeds, users, groups, sites, actions, templates)
  * training API {APP}/api/v3/training/hippo/api  (EdApp "hippo": courses, progress, certificates)
  * gRPC-web     {APP}/api/v3/s12.<service>/<Method>  (binary protobuf, decoded schema-less)
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from typing import Any, Iterable

import requests

from cli_anything.mitti.core import guard, redact
from cli_anything.mitti.core.logins import Login
from cli_anything.mitti.core.protowire import decode, encode, grpc_web_frame, grpc_web_unframe, to_plain

PUBLIC = os.environ.get("MITTI_PUBLIC_API", "https://api.safetyculture.io")
APP = os.environ.get("MITTI_APP_HOST", "https://app.au.safetyculture.com")
HIPPO = f"{APP}/api/v3/training/hippo/api"
RESET_URL = "https://app.mitti.com/api/v2/passwordreset"
SESSION_DIR = os.path.expanduser(os.environ.get("MITTI_SESSION_DIR", "~/.config/cli-anything-mitti/sessions"))
UA = "cli-anything-mitti/1.0 (+read-only)"


class MittiError(RuntimeError):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(redact.scrub_text(message))
        self.status = status


class AuthError(MittiError):
    pass


class ApiAccessError(MittiError):
    """The password was accepted or not applicable; this account/org cannot use the SafetyCulture HTTP API."""


API_UNAVAILABLE_MARKERS = (
    "requires an eligible subscription",
    "eligible subscription",
    "does not have access to the api",
    "api access is not available",
    "no api access",
    "api is not enabled",
)


def is_api_unavailable(status: int | None = None, message: str | None = None) -> bool:
    """True when SafetyCulture refused API access, not when the email/password is wrong."""
    text = (message or "").lower()
    return any(m in text for m in API_UNAVAILABLE_MARKERS)


def _session_file(email: str) -> str:
    return os.path.join(SESSION_DIR, hashlib.sha256(email.lower().encode()).hexdigest()[:24] + ".json")


def _save_token(email: str, token: str) -> None:
    os.makedirs(SESSION_DIR, mode=0o700, exist_ok=True)
    path = _session_file(email)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        json.dump({"email": email, "token": token, "at": time.time()}, fh)


def _load_token(email: str) -> str | None:
    try:
        with open(_session_file(email), encoding="utf-8") as fh:
            data = json.load(fh)
        tok = data.get("token")
        redact.remember(tok)
        return tok
    except (OSError, ValueError):
        return None


def forget_token(email: str) -> None:
    try:
        os.remove(_session_file(email))
    except OSError:
        pass


class MittiClient:
    def __init__(self, login: Login, http: requests.Session | None = None, use_cache: bool = True):
        self.login = login
        self.http = http or requests.Session()
        self.http.headers.update({"User-Agent": UA, "accept": "application/json"})
        self.use_cache = use_cache
        self._token: str | None = None
        self._me: dict | None = None
        self.requests_made = 0

    # ── auth ──────────────────────────────────────────────────────────────
    def authenticate(self, force: bool = False) -> str:
        if self._token and not force:
            return self._token
        if self.use_cache and not force:
            tok = _load_token(self.login.email)
            if tok:
                self._token = tok
                return tok
        url = f"{PUBLIC}/auth"
        guard.allow("POST", url)
        for attempt in range(4):
            self.requests_made += 1
            r = self.http.post(url, data={"username": self.login.email, "password": self.login.password, "grant_type": "password"}, timeout=30)
            if r.status_code != 429 or attempt == 3:
                break
            time.sleep(min(15.0, float(r.headers.get("retry-after") or (2 + attempt * 3))))
        if r.status_code != 200:
            msg = "bad credentials" if r.status_code in (400, 401, 403) else f"HTTP {r.status_code}"
            try:
                j = r.json()
                msg = j.get("error_description") or j.get("message") or j.get("error") or msg
            except ValueError:
                pass
            if is_api_unavailable(r.status_code, str(msg)):
                raise ApiAccessError(
                    f"SafetyCulture API is not available for {self.login.name}: {msg}",
                    r.status_code,
                )
            raise AuthError(f"Login failed for {self.login.name}: {msg}", r.status_code)
        tok = r.json().get("access_token")
        if not tok:
            raise AuthError(f"Login for {self.login.name} returned no token.")
        redact.remember(tok)
        self._token = tok
        if self.use_cache:
            _save_token(self.login.email, tok)
        return tok

    def _headers(self, extra: dict | None = None) -> dict:
        h = {"Authorization": f"Bearer {self.authenticate()}"}
        if extra:
            h.update(extra)
        return h

    def _send(self, method: str, url: str, *, rpc: str | None = None, internal: bool = False, retry: bool = True, **kw) -> requests.Response:
        guard.allow(method, url, rpc, internal)
        headers = self._headers(kw.pop("headers", None))
        for attempt in range(3):
            self.requests_made += 1
            r = self.http.request(method, url, headers=headers, timeout=kw.pop("timeout", 45), **kw)
            if r.status_code == 401 and retry:
                # cached token expired or revoked: log in again once
                forget_token(self.login.email)
                self._token = None
                headers = self._headers()
                retry = False
                continue
            if r.status_code == 429 and attempt < 2:
                time.sleep(float(r.headers.get("retry-after", 2 + attempt * 3)))
                continue
            return r
        return r

    # ── surfaces ──────────────────────────────────────────────────────────
    def get_json(self, url: str, params: dict | None = None, ok: Iterable[int] = (200,)) -> Any:
        r = self._send("GET", url, params=params)
        if r.status_code not in ok:
            raise MittiError(f"GET {url.split('?')[0]} → HTTP {r.status_code}: {r.text[:200]}", r.status_code)
        if not r.content:
            return None
        return r.json()

    def public(self, path: str, params: dict | None = None) -> Any:
        return self.get_json(f"{PUBLIC}{path}", params)

    def hippo(self, path: str, params: dict | None = None) -> Any:
        return self.get_json(f"{HIPPO}/{path.lstrip('/')}", params)

    def app(self, path: str, params: dict | None = None) -> Any:
        return self.get_json(f"{APP}{path}", params)

    def feed(self, name: str, limit: int | None = None, params: dict | None = None) -> list[dict]:
        """Follow a public-API feed (/feed/<name>) through all pages (or until `limit` rows)."""
        rows: list[dict] = []
        url = f"{PUBLIC}/feed/{name}"
        p = dict(params or {})
        while url:
            j = self.get_json(url, p)
            p = None
            rows.extend(j.get("data") or [])
            if limit and len(rows) >= limit:
                return rows[:limit]
            nxt = (j.get("metadata") or {}).get("next_page")
            url = f"{PUBLIC}{nxt}" if nxt else None
        return rows

    def rpc(self, method: str, fields: list | tuple = (), internal: bool = False) -> dict:
        """Call a read-only s12 gRPC-web method; returns the schema-less decoded message."""
        url = f"{APP}/api/v3/{method}"
        r = self._send("POST", url, rpc=method, internal=internal, data=grpc_web_frame(encode(fields)), headers={"content-type": "application/grpc-web+proto", "x-grpc-web": "1"})
        if r.status_code != 200:
            raise MittiError(f"{method} → HTTP {r.status_code}", r.status_code)
        data, trailers = grpc_web_unframe(r.content)
        status = trailers.get("grpc-status", r.headers.get("grpc-status", "0"))
        if status not in ("0", ""):
            raise MittiError(f"{method} → gRPC {status}: {trailers.get('grpc-message', r.headers.get('grpc-message', ''))}")
        return to_plain(decode(data)) if data else {}

    def download(self, url: str, path: str) -> int:
        """Download a (signed CDN) file to `path`. Returns bytes written."""
        guard.allow("GET", url)
        self.requests_made += 1
        r = self.http.get(url, timeout=120)
        if r.status_code != 200:
            raise MittiError(f"Download failed: HTTP {r.status_code}", r.status_code)
        with open(path, "wb") as fh:
            fh.write(r.content)
        return len(r.content)

    # ── identity ──────────────────────────────────────────────────────────
    def whoami(self) -> dict:
        if self._me is None:
            self._me = self.public("/accounts/user/v1/user:WhoAmI") or {}
        return self._me

    def user_uuid(self) -> str:
        uid = self.whoami().get("user_id", "")
        raw = uid.removeprefix("user_")
        return f"{raw[0:8]}-{raw[8:12]}-{raw[12:16]}-{raw[16:20]}-{raw[20:32]}" if len(raw) == 32 else raw


def request_password_reset(email: str, http: requests.Session | None = None, dry_run: bool = False) -> dict:
    """Ask Mitti to email a password-reset link (the only write this CLI performs)."""
    body = {"name": email}
    if dry_run:
        return {"ok": True, "dryRun": True, "request": {"method": "POST", "url": RESET_URL, "body": body}}
    guard.allow("POST", RESET_URL)
    s = http or requests.Session()
    r = s.post(RESET_URL, json=body, headers={"User-Agent": UA, "accept": "application/json"}, timeout=30)
    try:
        msg = r.json().get("message")
    except ValueError:
        msg = r.text[:200]
    return {"ok": 200 <= r.status_code < 300, "status": r.status_code, "message": msg, "dryRun": False}
