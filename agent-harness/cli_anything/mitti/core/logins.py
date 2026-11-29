"""Where Mitti logins come from: a JSON file, the GCP `mitti-logins` secret, or the Master Portal.

Entries are {name, email, password}. Passwords are registered with redact.remember() as soon as they
are loaded so they can never leak into output.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass

from cli_anything.mitti.core import redact

DEFAULT_ACCOUNT = os.environ.get("MITTI_DEFAULT_ACCOUNT", "abhiaus980@gmail.com")  # "Abhi Abhi"
FILE_CANDIDATES = ["/secrets/mitti-logins", "/secrets/mitti-logins.json"]
GCP_PROJECT = os.environ.get("MITTI_GCP_PROJECT", "cbr-automation-510513")
GCP_SECRET = os.environ.get("MITTI_LOGINS_SECRET", "mitti-logins")


@dataclass(frozen=True)
class Login:
    name: str
    email: str
    password: str

    def public(self) -> dict:
        return {"name": self.name, "email": self.email}


class LoginError(RuntimeError):
    pass


def _norm(s: str) -> str:
    return re.sub(r"[^a-z]+", " ", (s or "").lower()).strip()


def parse(raw: str) -> list[Login]:
    data = json.loads(raw)
    entries = data if isinstance(data, list) else data.get("logins") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        raise LoginError("Logins must be a JSON list of {name, email, password}.")
    out: list[Login] = []
    for i, e in enumerate(entries):
        email = str(e.get("email", "")).strip()
        password = str(e.get("password", ""))
        if "@" not in email or not password:
            continue
        out.append(Login(str(e.get("name") or email).strip(), email, password))
        redact.remember(password)
    return out


def _gcloud() -> str | None:
    for c in [shutil.which("gcloud"), "/home/box/google-cloud-sdk/bin/gcloud"]:
        if c and os.path.exists(c):
            return c
    return None


_cache: list[Login] | None = None


def load(path: str | None = None) -> list[Login]:
    """Load logins from --logins / MITTI_LOGINS_FILE / /secrets/mitti-logins / the GCP secret."""
    global _cache
    if _cache is not None and not path:
        return _cache
    path = path or os.environ.get("MITTI_LOGINS_FILE") or next((c for c in FILE_CANDIDATES if os.path.exists(c)), None)
    if path:
        with open(path, encoding="utf-8") as fh:
            logins = parse(fh.read())
    else:
        g = _gcloud()
        if not g:
            raise LoginError("No logins file and no gcloud: set MITTI_LOGINS_FILE or install gcloud for the mitti-logins secret.")
        r = subprocess.run([g, "secrets", "versions", "access", "latest", f"--secret={GCP_SECRET}", f"--project={GCP_PROJECT}"], capture_output=True, text=True, timeout=60)
        if r.returncode != 0:
            raise LoginError(f"Could not read the {GCP_SECRET} secret (gcloud exit {r.returncode}).")
        logins = parse(r.stdout)
    _cache = logins
    return logins


def pick(logins: list[Login], who: str | None) -> Login:
    """Find a login by email, exact name, or unique partial name. Default: Abhi's account."""
    who = (who or DEFAULT_ACCOUNT).strip()
    lw = who.lower()
    exact = [l for l in logins if l.email.lower() == lw or l.name.lower() == lw]
    if exact:
        return exact[0]
    n = _norm(who)
    words = n.split()
    hits = [l for l in logins if words and all(any(w2.startswith(w) for w2 in _norm(l.name).split()) for w in words)]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        raise LoginError(f'No Mitti login matches "{who}". Run `mitti accounts list`.')
    raise LoginError(f'"{who}" matches {len(hits)} logins: ' + ", ".join(h.name for h in hits))
