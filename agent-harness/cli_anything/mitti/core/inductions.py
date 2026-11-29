"""Induction types across every account: who has each course, who's done, who still owes it.

`scan()` logs into each account over plain HTTP (in parallel), reads its assigned courses and caches
the result (no secrets) in ~/.config/cli-anything-mitti/scan.json so `inductions list/who` and
`overdue` are instant until --refresh.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable

from cli_anything.mitti.core import training
from cli_anything.mitti.core.client import AuthError, MittiClient, MittiError
from cli_anything.mitti.core.logins import Login

CACHE = os.path.expanduser(os.environ.get("MITTI_SCAN_CACHE", "~/.config/cli-anything-mitti/scan.json"))
_HERE = os.path.dirname(os.path.dirname(__file__))


def _clients_catalog() -> dict[str, str]:
    try:
        with open(os.path.join(_HERE, "data", "induction-clients.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        return {i["courseId"]: i.get("client") for i in data.get("inductions", [])}
    except (OSError, ValueError):
        return {}


def scan_one(login: Login, make_client: Callable[[Login], MittiClient] = MittiClient) -> dict:
    t = time.time()
    c = make_client(login)
    row: dict[str, Any] = {"name": login.name, "email": login.email}
    try:
        c.authenticate()
        courses = training.assigned_courses(c)
        row.update({"ok": True, "courses": courses, "summary": training.summary(courses)})
    except AuthError as e:
        row.update({"ok": False, "error": "login failed", "detail": str(e)})
    except MittiError as e:
        row.update({"ok": False, "error": "read failed", "detail": str(e)})
    row["seconds"] = round(time.time() - t, 2)
    return row


def scan(logins: list[Login], workers: int = 8, make_client: Callable[[Login], MittiClient] = MittiClient, save: bool = True) -> dict:
    t = time.time()
    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        rows = list(ex.map(lambda l: scan_one(l, make_client), logins))
    result = {"scannedAt": dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z"), "seconds": round(time.time() - t, 2), "accounts": rows}
    if save:
        os.makedirs(os.path.dirname(CACHE), mode=0o700, exist_ok=True)
        fd = os.open(CACHE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as fh:
            json.dump(result, fh)
    return result


def cached(max_age_s: float | None = None) -> dict | None:
    try:
        with open(CACHE, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return None
    if max_age_s is not None and time.time() - os.path.getmtime(CACHE) > max_age_s:
        return None
    return data


def _days(a: str | None, b: str | None) -> int | None:
    pa, pb = training._parse(a), training._parse(b)
    if not pa or not pb:
        return None
    return round((pb - pa).total_seconds() / 86400)


def types(scan_result: dict, library: dict[str, dict] | None = None) -> list[dict]:
    """Group every account's courses by course → one row per induction type."""
    clients = _clients_catalog()
    library = library or {}
    by: dict[str, dict] = {}
    for acct in scan_result.get("accounts", []):
        if not acct.get("ok"):
            continue
        for co in acct.get("courses", []):
            key = co.get("courseId") or training.slug(co["title"])
            t = by.setdefault(key, {"courseId": co.get("courseId"), "title": co["title"], "slug": co.get("slug") or training.slug(co["title"]), "collection": co.get("collection") or None, "mandatory": False, "cleaners": [], "_due": [], "_expiry": []})
            t["mandatory"] = t["mandatory"] or bool(co.get("mandatory"))
            if co.get("dueAt"):
                t["_due"].append(co["dueAt"])
            d = _days(co.get("completedAt"), co.get("expiresAt"))
            if d is not None:
                t["_expiry"].append(d)
            t["cleaners"].append({"name": acct["name"], "email": acct["email"], "state": co["state"], "percent": co.get("percent"), "dueAt": co.get("dueAt"), "completedAt": co.get("completedAt"), "expiresAt": co.get("expiresAt")})
    out = []
    for t in by.values():
        lib = library.get(t["courseId"] or "", {}) or next((v for v in library.values() if (v.get("title") or "").strip().lower() == t["title"].strip().lower()), {})
        t["courseId"] = t["courseId"] or lib.get("id")
        states = [c["state"] for c in t["cleaners"]]
        exp = t.pop("_expiry")
        due = sorted(set(d[:10] for d in t.pop("_due")))
        t["client"] = clients.get(t["courseId"] or "") or t.pop("_client", None) or ("JLL" if "jll" in t["title"].lower() else "Dimeo Cleaning Services")
        t["dueRule"] = ("due " + (due[0] if len(due) == 1 else f"{due[0]} … {due[-1]} ({len(due)} different dates, set per assignment)")) if due else ("mandatory, no due date" if t["mandatory"] else "optional, no due date")
        rec = lib.get("isRecurring")
        db = lib.get("dueBy") or {}
        if db.get("type") == "relative" and db.get("days"):
            t["dueRule"] = f"due {db['days']} days after assignment" + (f" (current due dates {due[0]}…{due[-1]})" if due else "")
        t["mandatory"] = t["mandatory"] or bool(lib.get("isMandatory"))
        t["expiryRule"] = (f"expires ~{int(statistics.median(exp))} days after completion" if exp else ("recurring" if rec else "no expiry seen"))
        t["recurring"] = bool(rec) if rec is not None else bool(exp)
        t["assigned"] = len(states)
        t["done"] = states.count("done")
        t["owed"] = len(states) - t["done"]
        t["overdue"] = states.count("overdue")
        t["expired"] = states.count("expired")
        t["cleaners"].sort(key=lambda c: (c["state"] == "done", c["name"].lower()))
        out.append(t)
    out.sort(key=lambda t: (-t["owed"], -t["assigned"], t["title"].lower()))
    return out


def library_index(c: MittiClient) -> dict[str, dict]:
    """Course library rules (mandatory / recurring / due) as seen by one account."""
    try:
        j = c.hippo("courses/", {"pageSize": 1000, "page": 1}) or {}
    except MittiError:
        return {}
    return {x.get("id") or x.get("courseId"): {"id": x.get("id"), "title": x.get("title"), "percentageRequired": x.get("completionLessonsPercentage"), "lessonsCount": x.get("lessonsCount"), "isMandatory": x.get("isMandatory"), "isRecurring": x.get("isRecurring"), "dueBy": x.get("dueBy"), "status": x.get("courseStatus")} for x in j.get("items") or []}


def find_type(rows: list[dict], query: str) -> dict:
    q = query.strip().lower()
    hits = [r for r in rows if r["courseId"] == query or r["slug"] == training.slug(query) or r["title"].lower() == q]
    if not hits:
        hits = [r for r in rows if q in r["title"].lower() or training.slug(query) in r["slug"]]
    if len(hits) != 1:
        raise LookupError(f'"{query}" matches {len(hits)} induction types' + (": " + "; ".join(h["title"] for h in hits[:12]) if hits else ""))
    return hits[0]


def overdue(scan_result: dict) -> list[dict]:
    out = []
    for a in scan_result.get("accounts", []):
        for co in a.get("courses", []) if a.get("ok") else []:
            if co["state"] in ("overdue", "expired"):
                out.append({"name": a["name"], "email": a["email"], "course": co["title"], "state": co["state"], "dueAt": co.get("dueAt"), "expiresAt": co.get("expiresAt"), "percent": co.get("percent")})
    out.sort(key=lambda r: (r["name"].lower(), r["course"].lower()))
    return out


def from_portal(timeout: int = 60) -> dict:
    """Per-cleaner course states from the Master Portal (filled twice daily by the scheduled
    read-only audit), so `inductions who` needs no extra logins into cleaners' accounts."""
    import shutil
    import subprocess
    exe = shutil.which("maildash") or os.path.expanduser("~/.local/bin/maildash")
    if not os.path.exists(exe):
        raise MittiError("maildash isn't installed, so the portal's per-cleaner data isn't available. Use --scan.")
    r = subprocess.run([exe, "compliance", "mitti", "--json"], capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise MittiError("Couldn't read the portal's Mitti data (maildash compliance mitti).")
    v = json.loads(r.stdout)
    accounts = []
    for cl in v.get("cleaners", []):
        courses = []
        for co in cl.get("courses", []):
            st = co.get("state")
            state = "done" if st == "done" else "overdue" if st == "overdue" else ("in-progress" if (co.get("percent") or 0) > 0 else "not-started")
            courses.append({"courseId": None, "title": co.get("title", ""), "slug": training.slug(co.get("title", "")), "state": state, "percent": co.get("percent"), "dueAt": co.get("dueAt"), "completedAt": co.get("completedAt"), "expiresAt": co.get("expiresAt"), "mandatory": False})
        accounts.append({"name": cl.get("name"), "email": cl.get("email"), "ok": True, "courses": courses})
    return {"source": "Master Portal (scheduled read-only audit)", "scannedAt": v.get("syncedAt"), "accounts": accounts}
