"""Read phase for `mitti run`: log in and collect everything the dry run needs, using GET requests only.

Runs inside guard.strict_read_only(), so any non-GET (other than the login POST) raises before it is sent.
Returns plain data; the simulation itself (core/dryrun.py) never sees a client.
"""
from __future__ import annotations

import copy
import datetime as dt
import threading
from typing import Any

from cli_anything.mitti.core import flows, guard, training
from cli_anything.mitti.core.client import MittiClient, MittiError


def _attempt_position(att: Any) -> list[str]:
    """Slide ids recorded in the learner's current (unfinished) attempt, as returned by
    GET lesson-progress/attempts. Shape seen: {"attemptId": .., "slides": [...]}. Only ids are kept."""
    ids: list[str] = []
    for s in (att or {}).get("slides") or []:
        if isinstance(s, str):
            ids.append(s)
        elif isinstance(s, dict):
            v = s.get("slideId") or s.get("id")
            if v:
                ids.append(str(v))
    return ids


_FLOW_CACHE: dict[str, dict] = {}
_LOCK = threading.Lock()


def _flow(c: MittiClient, course_id: str, title: str) -> dict:
    """Course flow map; a fully observed map is reused for other accounts in the same process (slide content is
    the same for everyone — only progress is per-account)."""
    with _LOCK:
        hit = _FLOW_CACHE.get(course_id)
    if hit:
        return copy.deepcopy(hit)
    f = flows.course_flow(c, course_id, title)
    if str(f.get("coverage", "")).startswith("full"):
        with _LOCK:
            _FLOW_CACHE[course_id] = copy.deepcopy(f)
    return f


def collect(c: MittiClient, course_filter: str | None = None) -> dict:
    with guard.strict_read_only():
        c.authenticate()
        courses = training.assigned_courses(c)
        out: dict[str, Any] = {"account": c.login.name, "readAt": dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z"), "courses": []}
        for co in courses:
            if course_filter and course_filter.lower() not in co["title"].lower() and course_filter != co["courseId"]:
                continue
            entry: dict[str, Any] = {k: co.get(k) for k in ("courseId", "title", "collection", "state", "percent", "lessonsCompleted", "lessonsTotal", "dueAt", "completedAt", "expiresAt")}
            if co.get("completed") and co.get("state") != "expired":
                entry["status"] = "done"
                out["courses"].append(entry)
                continue
            flow = _flow(c, co["courseId"], co["title"])
            ids = [l.get("lessonId") for l in flow["lessons"] if l.get("lessonId")]
            lp: dict[str, dict] = {}
            att: dict[str, Any] = {}
            if ids:
                q = {f"lessonIds[{i}]": x for i, x in enumerate(ids)}
                try:
                    for row in c.hippo("lesson-progress", q) or []:
                        lp[row.get("lessonId")] = {k: row.get(k) for k in ("opened", "completed", "completedDate", "numberOfFailedAttempts", "unlocked")}
                except MittiError:
                    pass
                try:
                    raw = c.hippo("lesson-progress/attempts", q) or {}
                    att = {k: _attempt_position(v) for k, v in raw.items()} if isinstance(raw, dict) else {}
                except MittiError:
                    pass
            for l in flow["lessons"]:
                l["progress"] = lp.get(l.get("lessonId")) or {}
                l["attemptSlides"] = att.get(l.get("lessonId")) or []
            done_lessons = sum(1 for l in flow["lessons"] if l["progress"].get("completed"))
            entry["status"] = "part-way" if (co.get("percent") or 0) > 0 or done_lessons or any(l["attemptSlides"] for l in flow["lessons"]) else "not started"
            entry["flow"] = flow
            out["courses"].append(entry)
        out["requests"] = c.requests_made
        return out
