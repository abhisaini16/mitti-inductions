"""Training (EdApp "hippo") reads: assigned courses with progress, course detail, certificates."""
from __future__ import annotations

import datetime as dt
import re
from typing import Any

from cli_anything.mitti.core.client import MittiClient


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")


def _parse(d: str | None) -> dt.datetime | None:
    if not d:
        return None
    try:
        s = re.sub(r"(\.\d{6})\d+", r"\1", d.replace("Z", "+00:00"))
        v = dt.datetime.fromisoformat(s)
        return v if v.tzinfo else v.replace(tzinfo=dt.timezone.utc)
    except ValueError:
        return None


def course_state(course: dict, now: dt.datetime | None = None) -> str:
    """done | overdue | in-progress | not-started"""
    now = now or dt.datetime.now(dt.timezone.utc)
    if course.get("completed"):
        exp = _parse(course.get("expiresAt"))
        return "expired" if exp and exp < now else "done"
    due = _parse(course.get("dueAt"))
    if course.get("overdueFlag") or (due and due < now):
        return "overdue"
    return "in-progress" if (course.get("percent") or 0) > 0 else "not-started"


def assigned_courses(c: MittiClient) -> list[dict]:
    cols = c.hippo("course-collections/sync", {"pageSize": 999, "includeDrafts": "false", "page": 1}) or {}
    courses: list[dict] = []
    seen = set()
    for col in cols.get("items") or []:
        for co in col.get("courses") or []:
            if co.get("courseId") in seen:
                continue
            seen.add(co.get("courseId"))
            courses.append({
                "courseId": co.get("courseId"),
                "title": (co.get("title") or "").strip(),
                "collection": (col.get("title") or "").strip(),
                "company": co.get("companyName"),
                "lessons": len(co.get("lessons") or []),
                "dueAt": ((co.get("dueBy") or {}).get("date")) or None,
                "mandatory": bool(co.get("mandatory")),
                "overdueFlag": bool((co.get("mandatory") or {}).get("overdue")) if isinstance(co.get("mandatory"), dict) else False,
            })
    if courses:
        q = {f"courseIds[{i}]": x["courseId"] for i, x in enumerate(courses)}
        prog = c.hippo("courseprogress/sync", q) or {}
        by = {p.get("courseId"): p for p in prog.get("items") or []}
        for x in courses:
            p = by.get(x["courseId"]) or {}
            x.update({
                "completed": bool(p.get("completed")),
                "percent": round(100 * float(p.get("percentageCompleted") or 0)),
                "lessonsCompleted": p.get("lessonsCompleted"),
                "lessonsTotal": p.get("lessonsTotal") or x["lessons"],
                "score": p.get("score"),
                "openedAt": p.get("openedDate"),
                "completedAt": p.get("completedDate"),
                "expiresAt": p.get("completionExpiryDate"),
                "certificate": bool(p.get("certificateUrl")),
            })
            x["state"] = course_state(x)
            x["slug"] = slug(x["title"])
    return courses


def summary(courses: list[dict]) -> dict:
    states = [x["state"] for x in courses]
    return {
        "total": len(courses),
        "done": states.count("done"),
        "overdue": states.count("overdue"),
        "inProgress": states.count("in-progress"),
        "notStarted": states.count("not-started"),
        "expired": states.count("expired"),
        "certificates": sum(1 for x in courses if x.get("certificate")),
    }


def find_course(courses: list[dict], query: str) -> dict:
    q = query.strip().lower()
    hits = [x for x in courses if x["courseId"] == query or x["slug"] == slug(query) or x["title"].lower() == q]
    if not hits:
        hits = [x for x in courses if q in x["title"].lower() or slug(query) in x["slug"]]
    if len(hits) != 1:
        raise LookupError(f'"{query}" matches {len(hits)} courses' + (": " + ", ".join(h["title"] for h in hits) if hits else ""))
    return hits[0]


def course_detail(c: MittiClient, course_id: str) -> dict:
    info = c.hippo(f"courses/{course_id}/sync") or {}
    ci = info.get("courseInfo") or info
    lessons = c.hippo(f"course/{course_id}/lessons", {"versionType": "Published"}) or []
    return {
        "courseId": course_id,
        "title": ci.get("title"),
        "description": ci.get("description"),
        "versionNumber": ci.get("versionNumber"),
        "percentageRequired": ci.get("percentageRequired"),
        "prerequisites": ci.get("prerequisites"),
        "lessons": [{"lessonId": l.get("lessonId"), "title": l.get("title"), "type": l.get("lessonType")} for l in lessons],
    }


def certificates(c: MittiClient) -> list[dict]:
    j = c.hippo("user-course-certificates", {"pageSize": 200, "page": 1}) or {}
    return [{"certificateId": x.get("userCourseCertificateId"), "courseId": x.get("courseId"), "title": x.get("courseTitle"), "completedAt": x.get("completedAt")} for x in j.get("items") or []]


def certificate_url(c: MittiClient, certificate_id: str) -> str:
    j = c.hippo(f"user-course-certificates/{certificate_id}/download-link") or {}
    if not j.get("url"):
        raise LookupError("Mitti returned no download link for that certificate.")
    return j["url"]


def extras(c: MittiClient) -> dict[str, Any]:
    """Other learner-side reads shown on the Training home screen."""
    out: dict[str, Any] = {}
    for key, path, params in [
        ("plan", "billing/plan", None),
        ("appFeatures", "accounts/appFeatures", None),
        ("homeWidgets", "home-screen/for-you/widgets", None),
        ("upNextCriteria", "home-screen/for-you/up-next/criteria", None),
        ("playlists", "playlists/sync", None),
        ("rapidRefresh", "rapid-refresh/sessions", None),
        ("conferences", "conferences/upcoming", None),
        ("banners", "banners/sync", {"includeCourseBanners": "true"}),
        ("stars", "stars", None),
        ("leaderboards", "v2/leaderBoard/instance/getAll", None),
        ("progress", "user-progress/current", None),
        ("achievements", "custom-achievements/sync", None),
    ]:
        try:
            out[key] = c.hippo(path, params)
        except Exception as e:  # keep going: one blocked section shouldn't hide the rest
            out[key] = {"error": str(e)}
    return out
