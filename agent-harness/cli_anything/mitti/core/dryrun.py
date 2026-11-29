"""Offline dry-run walkthrough for `mitti run`.

SIMULATION ONLY. This module has no HTTP client and imports nothing that can make a network call: it takes the
plain data gathered by core/runplan.py and prints what a learner *would* do. It never chooses, records or reveals
an answer, and there is no live mode.
"""
from __future__ import annotations

from typing import Any

# seconds per slide kind, plus reading time for text (≈ 200 words/minute)
_BASE = {"reading": 8, "interactive": 15, "quiz": 25, "video": 60, "document": 30, "upload": 60, "signature": 20, "survey": 15, "exit": 3}


def _words(step: dict) -> int:
    c = step.get("content") or {}
    txt = " ".join((c.get("text") or []) + (c.get("questions") or []) + list((c.get("quiz") or {}).get("options") or []) + list((c.get("quiz") or {}).get("statements") or []))
    return len(txt.split())


def _seconds(step: dict) -> float:
    return _BASE.get(step.get("kind"), 10) + _words(step) * 0.3


def _button(step: dict, roles=("done button", "button")) -> str | None:
    for r in roles:
        for c in step.get("controls") or []:
            if c.get("role") == r:
                return c.get("label")
    return None


def step_lines(step: dict) -> list[str]:
    kind = step.get("kind")
    title = step.get("title") or step.get("type")
    btn = _button(step)
    instr = _button(step, ("instruction",))
    c = step.get("content") or {}
    qz = c.get("quiz")
    if qz:
        lines = [f"would: answer {step.get('template') or step.get('type')} — {title}"]
        for q in c.get("questions") or []:
            lines.append(f"    question: {q}")
        if qz.get("instruction"):
            lines.append(f"    instruction: {qz['instruction']}")
        for key, label in (("statements", "statement"), ("items", "item"), ("left", "term")):
            for x in qz.get(key) or []:
                lines.append(f"    {label}: {x}")
        if qz.get("options"):
            lines.append(f"    options ({qz.get('selection')}; {qz.get('optionsOrder')}):")
            lines += [f"      - {o}" for o in qz["options"]]
        lines.append(f"    would: select an answer → submit → feedback → '{btn or 'Continue'}'  (no answer chosen in simulation)")
        return lines
    if kind == "exit":
        return [f"would: Exit Lesson — button '{_button(step, ('button',)) or 'Exit Lesson'}'"]
    if kind == "survey":
        opts = c.get("options") or []
        return [f"would: answer declaration/survey — {title}"] + [f"      - {o}" for o in opts] + [f"    would: select an option → '{btn or 'Continue'}'  (no option chosen in simulation)"]
    verb = {"reading": "read", "interactive": "interact with", "video": "watch", "document": "open document", "upload": "upload", "signature": "sign"}.get(kind, "view")
    extra = f" ({instr})" if instr else ""
    return [f"would: {verb} '{title}'{extra} — button '{btn or 'next'}'"]


def simulate_course(course: dict) -> dict:
    """Walk the remaining slides of one incomplete course, from the learner's current position."""
    flow = course.get("flow") or {}
    lessons_out = []
    tot = {"lessons": 0, "slides": 0, "quizzes": 0, "seconds": 0.0, "unmapped": 0}
    for l in flow.get("lessons") or []:
        if (l.get("progress") or {}).get("completed"):
            continue
        steps = l.get("steps") or []
        if not steps:
            lessons_out.append({"lesson": l.get("title"), "start": None, "lines": ["(slides not observed for this lesson — cannot simulate)"]})
            tot["lessons"] += 1
            tot["unmapped"] += 1
            continue
        seen = set(l.get("attemptSlides") or [])
        start = 0
        for i, s in enumerate(steps):
            if s.get("slideId") in seen:
                start = i + 1
        start = min(start, len(steps) - 1)
        remaining = steps[start:]
        lines = [f"(resume at slide {start + 1} of {len(steps)})" if start else f"(start at slide 1 of {len(steps)})"]
        for n, s in enumerate(remaining, start + 1):
            for j, ln in enumerate(step_lines(s)):
                lines.append(f"{n:>3}. {ln}" if j == 0 else f"     {ln}")
        tot["lessons"] += 1
        tot["slides"] += len(remaining)
        tot["quizzes"] += sum(1 for s in remaining if (s.get("content") or {}).get("quiz"))
        tot["seconds"] += sum(_seconds(s) for s in remaining)
        lessons_out.append({"lesson": l.get("title"), "start": start + 1, "slides": len(remaining), "lines": lines})
    return {"courseId": course.get("courseId"), "title": course.get("title"), "status": course.get("status"), "state": course.get("state"),
            "dueAt": course.get("dueAt"), "coverage": flow.get("coverage"), "lessons": lessons_out,
            "summary": {"remainingLessons": tot["lessons"], "remainingSlides": tot["slides"], "remainingQuizzes": tot["quizzes"],
                        "estimatedMinutes": round(tot["seconds"] / 60, 1), "unmappedLessons": tot["unmapped"]}}


def simulate(read: dict) -> dict:
    """Per-cleaner report. Input is the plain dict from runplan.collect()."""
    courses = read.get("courses") or []
    done = [c for c in courses if c.get("status") == "done"]
    sims = [simulate_course(c) for c in courses if c.get("status") != "done"]
    return {"account": read.get("account"), "readAt": read.get("readAt"), "mode": "SIMULATION — nothing was sent, started, answered or completed",
            "done": [{"title": c["title"], "completedAt": c.get("completedAt"), "expiresAt": c.get("expiresAt")} for c in done],
            "incomplete": sims,
            "summary": {"courses": len(courses), "done": len(done), "incomplete": len(sims),
                        "remainingSlides": sum(s["summary"]["remainingSlides"] for s in sims),
                        "remainingQuizzes": sum(s["summary"]["remainingQuizzes"] for s in sims),
                        "estimatedMinutes": round(sum(s["summary"]["estimatedMinutes"] for s in sims), 1)},
            "readRequests": read.get("requests")}


def render(rep: dict) -> str:
    out = [f"=== {rep['account']} — {rep['mode']}", f"Courses: {rep['summary']['done']}/{rep['summary']['courses']} done"]
    for d in rep["done"]:
        out.append(f"  ✓ {d['title']} (completed {(d.get('completedAt') or '')[:10]}{', expires ' + d['expiresAt'][:10] if d.get('expiresAt') else ''})")
    for s in rep["incomplete"]:
        out.append("")
        out.append(f"▶ {s['title']} — {s['status']} ({s['state']}{', due ' + s['dueAt'][:10] if s.get('dueAt') else ''}) · map: {s.get('coverage')}")
        for l in s["lessons"]:
            out.append(f"  Lesson: {l['lesson']}")
            out += [f"    {x}" for x in l["lines"]]
        sm = s["summary"]
        out.append(f"  Summary: {sm['remainingLessons']} lesson(s), {sm['remainingSlides']} slide(s), {sm['remainingQuizzes']} quiz slide(s), ~{sm['estimatedMinutes']} min" + (f", {sm['unmappedLessons']} lesson(s) not mapped" if sm["unmappedLessons"] else ""))
    sm = rep["summary"]
    out.append("")
    out.append(f"TOTAL for {rep['account']}: {sm['incomplete']} incomplete course(s), {sm['remainingSlides']} slides, {sm['remainingQuizzes']} quiz slides, ~{sm['estimatedMinutes']} min · read requests: {rep.get('readRequests')} (GET only) · writes: 0")
    return "\n".join(out)
