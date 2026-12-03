"""Shape `mitti run` results for the CBR Master Portal ("Mitti – what's left").

Pure data transform (no network). Input: per-account read data from runplan.collect(). Output: one snapshot with
  * cleaners[]: per-course status, resume point, slides/quizzes left and minutes (simulation only)
  * flows{courseId}: the step list for each incomplete course, shared by every cleaner who owes it.
Quiz steps carry the question, options and selection type only — never correctness, answer keys or explanations.
"""
from __future__ import annotations

import datetime as dt
from typing import Any

from cli_anything.mitti.core import dryrun
from cli_anything.mitti.core.client import is_api_unavailable

MAX_STEPS = 250


def _step(s: dict) -> dict:
    out: dict[str, Any] = {"k": s.get("kind"), "t": dryrun._title(s)[:160]}
    b = dryrun._button(s)
    if b:
        out["b"] = b[:60]
    ins = dryrun._button(s, ("instruction",))
    if ins:
        out["i"] = ins[:80]
    qz = (s.get("content") or {}).get("quiz")
    if qz:
        qs = [dryrun._clean(x) for x in (s.get("content") or {}).get("questions") or []]
        q: dict[str, Any] = {"sel": qz.get("selection"), "q": [x[:300] for x in qs if x and x != "[image]"][:4]}
        for key in ("options", "statements", "items", "left"):
            if qz.get(key):
                q[key] = [dryrun._clean(x)[:200] for x in qz[key]][:20]
        for key in ("card", "blanks", "timer", "optionsOrder"):
            if qz.get(key):
                q[key] = qz[key] if isinstance(qz[key], int) else str(qz[key])[:200]
        if qz.get("chat"):
            q["chat"] = dryrun._clean(qz["chat"].get("message"))[:300]
        out["quiz"] = q
    elif s.get("kind") == "survey":
        out["options"] = [dryrun._clean(x)[:200] for x in (s.get("content") or {}).get("options") or []][:6]
    return out


def _flow_entry(course: dict) -> dict:
    lessons = []
    n = 0
    for l in (course.get("flow") or {}).get("lessons") or []:
        steps = [_step(s) for s in l.get("steps") or []]
        n += len(steps)
        lessons.append({"title": (l.get("title") or "").strip()[:160], "steps": steps if n <= MAX_STEPS else steps[: max(0, MAX_STEPS - (n - len(steps)))], "mapped": bool(steps)})
    return {"title": course.get("title"), "coverage": (course.get("flow") or {}).get("coverage"), "lessons": lessons}


def _state(course: dict) -> str:
    st = course.get("state")
    if course.get("status") == "done":
        return "done"
    if st in ("overdue", "expired"):
        return "overdue"
    return "part-way" if course.get("status") == "part-way" else "not-started"


def build(results: list[dict], extra_cleaners: set[str] | None = None, now: dt.datetime | None = None) -> dict:
    """results: [{"name", "email", "read": runplan output} | {"name", "email", "error"}]"""
    extra_cleaners = {x.strip().lower() for x in (extra_cleaners or set()) if x.strip()}
    holders: dict[str, set[str]] = {}
    for r in results:
        for co in (r.get("read") or {}).get("courses") or []:
            holders.setdefault(co.get("courseId"), set()).add(r["name"])
    flows: dict[str, dict] = {}
    cleaners = []
    for r in results:
        if not r.get("read"):
            # API subscription / no-API-access is not a bad password. Leave courses empty so the
            # portal (and runplan.js) can fill them from the successful browser audit.
            if r.get("apiUnavailable") or is_api_unavailable(message=r.get("error") or ""):
                cleaners.append({"name": r["name"], "email": r["email"], "ok": True, "apiUnavailable": True, "error": None, "courses": [], "left": None})
            else:
                cleaners.append({"name": r["name"], "email": r["email"], "ok": False, "error": (r.get("error") or "not read")[:200]})
            continue
        rows = []
        for co in r["read"].get("courses") or []:
            st = _state(co)
            extra = r["name"].strip().lower() in extra_cleaners and (bool((co.get("collection") or "").strip()) or holders.get(co.get("courseId"), set()) == {r["name"]})
            row: dict[str, Any] = {"courseId": co.get("courseId"), "title": co.get("title"), "state": st, "dueAt": co.get("dueAt"), "completedAt": co.get("completedAt"),
                                   "expiresAt": co.get("expiresAt"), "percent": co.get("percent"), "lessonsDone": co.get("lessonsCompleted"), "lessonsTotal": co.get("lessonsTotal")}
            if extra:
                row["extra"] = True
            if st != "done":
                sim = dryrun.simulate_course(co)
                sm = sim["summary"]
                row.update({"resume": sim.get("resumeAt"), "slidesLeft": sm["remainingSlides"], "quizzesLeft": sm["remainingQuizzes"], "minutes": sm["estimatedMinutes"],
                            "lessonsLeft": sm["remainingLessons"], "unmapped": sm["unmappedLessons"]})
                if r.get("read") and co.get("courseId") not in flows:
                    flows[co["courseId"]] = _flow_entry(co)
                # global index of the resume step in the course's flattened step list
                if sim.get("resumeAt"):
                    lessons = (co.get("flow") or {}).get("lessons") or []
                    idx = sum(len(l.get("steps") or []) for l in lessons[: sim["resumeAt"]["lesson"] - 1]) + sim["resumeAt"]["slide"] - 1
                    row["resume"] = {k: v for k, v in sim["resumeAt"].items() if k in ("lesson", "of", "lessonTitle", "slide", "slides", "basis")} | {"step": idx}
            rows.append(row)
        left = [x for x in rows if x["state"] != "done" and not x.get("extra")]
        extra_left = [x for x in rows if x["state"] != "done" and x.get("extra")]
        cleaners.append({"name": r["name"], "email": r["email"], "ok": True, "courses": rows,
                         "left": {"courses": len(left), "minutes": round(sum(x.get("minutes") or 0 for x in left), 1), "slides": sum(x.get("slidesLeft") or 0 for x in left),
                                  "quizzes": sum(x.get("quizzesLeft") or 0 for x in left), "overdue": sum(1 for x in left if x["state"] == "overdue")},
                         "extraLeft": {"courses": len(extra_left), "minutes": round(sum(x.get("minutes") or 0 for x in extra_left), 1)} if extra_left else None})
    when = (now or dt.datetime.now(dt.timezone.utc)).isoformat().replace("+00:00", "Z")
    return {"version": 1, "source": "mitti-plan", "syncedAt": when, "mode": "simulation (read-only; nothing started, answered or completed)", "cleaners": cleaners, "flows": flows}
