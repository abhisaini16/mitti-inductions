"""Documentation of each induction's completion flow, from read-only course/lesson METADATA only.

Nothing here opens the course player, starts a lesson, answers a question or records progress.
Lesson slide metadata (GET lessons/sync) is only readable for courses assigned to the account; for
others we fall back to the structure snapshot taken earlier from Abhi's account, and anything not
visible either way is marked "not observed". Quiz answers are deliberately never read out or stored.
"""
from __future__ import annotations

import html
import json
import os
import re
from typing import Any

from cli_anything.mitti.core.client import MittiClient, MittiError

_HERE = os.path.dirname(os.path.dirname(__file__))

QUIZ = {"multiple-choice-game", "multiple-choice", "game-true-or-false", "circle-the-answer", "missing-word", "multiple-choice-survey", "quiz", "survey", "word-match", "sequence-quiz"}
INTERACTIVE = {"comparison", "categorise", "categorize", "reveal", "expandable-list", "scratch-to-reveal", "connect", "drag-to-match", "chat", "list", "dial", "slider"}

# What the learner does on each slide kind, and which (write) player endpoints the bundle defines for
# recording it. These are documented, never called. Per-button mapping wasn't observed (we don't open
# the player), so the endpoints are listed per kind, from the training-learn route table.
KIND_INFO = {
    "reading": ("Read / swipe through content, then tap the continue control", ["api/Interactions/batch (view events)"]),
    "interactive": ("Interact (drag, reveal, compare, categorise) until the slide unlocks, then continue", ["api/Interactions/batch", "api/game (scored games)"]),
    "quiz": ("Answer question(s); the player scores the attempt (answers are not documented here)", ["api/Interactions/batch", "api/game", "api/lesson-progress/{id}/attempt"]),
    "video": ("Watch the video to the end, then continue", ["api/Interactions/batch"]),
    "document": ("Open / scroll the document, then continue", ["api/Interactions/batch"]),
    "upload": ("Upload a file (photo / document)", ["api/Interactions/batch"]),
    "signature": ("Sign / acknowledge on screen", ["api/Interactions/batch"]),
    "survey": ("Answer survey question(s) (not scored)", ["api/Interactions/batch"]),
    "exit": ("Lesson end screen: tap the finish button to close the lesson", ["api/lesson-progress", "api/slide-progress", "api/stars"]),
}


def bucket(t: str) -> str:
    n = (t or "").lower()
    if "survey" in n:
        return "survey"
    if n in QUIZ or "choice" in n or "quiz" in n or "true-or-false" in n:
        return "quiz"
    if n == "exit":
        return "exit"
    if n in INTERACTIVE:
        return "interactive"
    for k in ("video", "upload", "sign"):
        if k in n:
            return "signature" if k == "sign" else k
    if "document" in n or "pdf" in n:
        return "document"
    return "reading"


def _text(v: Any, n: int = 90) -> str | None:
    if not isinstance(v, str) or not v.strip():
        return None
    s = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", v))).strip()
    return (s[: n - 1] + "…") if len(s) > n else s or None


def _has_video(data: Any) -> bool:
    return bool(re.search(r"(youtube|vimeo|\.mp4|\.m3u8|video)", json.dumps(data), re.I)) if data else False


_URL_ONLY = re.compile(r"^\s*https?://\S+\s*$")


def _plain(v: Any) -> list[str]:
    """HTML/markdown text → learner-visible lines (images become [image])."""
    if not isinstance(v, str) or not v.strip():
        return []
    if _URL_ONLY.match(v):
        return ["[image]"]
    t = re.sub(r"(?i)<br\s*/?>|</p>|</h\d>|</li>|<hr\s*/?>|</div>", "\n", v)
    t = re.sub(r"(?i)<li[^>]*>", "• ", t)
    t = html.unescape(re.sub(r"<[^>]+>", "", t))
    lines = []
    for ln in t.split("\n"):
        ln = re.sub(r"^\s*#{1,6}\s*", "", ln).strip()
        ln = re.sub(r"^[*-]\s+", "• ", ln)
        if ln and ln not in ("**", "*") and not re.fullmatch(r"[-–—_*\s]{3,}", ln):
            lines.append(ln)
    return lines


def _media(block: Any) -> list[str]:
    if not isinstance(block, dict):
        return _plain(block) if isinstance(block, str) else []
    out = []
    if block.get("contentType") == "image" or (isinstance(block.get("content"), str) and _URL_ONLY.match(block.get("content") or "")):
        if block.get("content"):
            out.append("[image]")
    else:
        out += _plain(block.get("content"))
    for k in ("caption", "label", "title", "description"):
        out += _plain(block.get(k))
    return out


# Fields that hold answers, answer keys, feedback or explanations: never read for content.
ANSWER_FIELDS = {"answer", "answers", "categories", "pairs", "words", "statements", "additionalContent", "reject", "correct", "isCorrect", "takeaway"}
SAFE_SURVEY = {"multiple-choice-survey"}  # declarations/surveys: options are not graded


def slide_content(slide: dict) -> dict:
    """Full learner-visible text of a slide. Quiz/game slides: question text only — never options' correctness,
    answer keys, feedback or explanations."""
    d = slide.get("data") if isinstance(slide.get("data"), dict) else {}
    t = slide.get("type") or ""
    kind = bucket(t)
    head = _plain(d.get("title")) + _plain(d.get("subtitle"))
    if t in SAFE_SURVEY:
        q = d.get("question") or {}
        return {"text": _plain(q.get("content")) or head, "options": [x for a in (d.get("answers") or []) for x in _plain(a.get("content"))]}
    scored = kind == "quiz" or d.get("game") is not None or "answer" in d
    if scored:
        meta_q = [(q.get("question") or {}).get("content") for q in (slide.get("metadata") or {}).get("questions") or []]
        meta_q = [m for m in meta_q if isinstance(m, str) and m.strip()]
        if t == "missing-word":
            sentence = " ".join(head)
            for w in sorted(set(meta_q) | set(x for x in (d.get("words") or []) if isinstance(x, str)), key=len, reverse=True):
                sentence = re.sub(rf"\b{re.escape(w)}\b", "____", sentence, flags=re.I)
            return {"questions": [sentence] if sentence else []}
        qs = list(head)
        if t in ("game-true-or-false", "drag-to-match", "chat", "connect"):
            items = [x for m in meta_q for x in _plain(m)]
            if t in ("game-true-or-false", "drag-to-match"):
                items = sorted(set(items), key=items.index)
                return {"questions": qs, "statements": items}
            qs += [x for x in items if x not in qs]
        return {"questions": [q for q in qs if q]}
    out: list[str] = list(head)
    c = d.get("content")
    if isinstance(c, str):
        out += _plain(c)
    elif isinstance(c, list):
        for b in c:
            out += _media(b)
    for li in d.get("list") or []:
        if isinstance(li, dict):
            tt, cc = _plain(li.get("title")), _plain(li.get("content"))
            out += ([f"• {tt[0]}"] + tt[1:] if tt else []) + [f"  {x}" for x in cc]
        else:
            out += [f"• {x}" if i == 0 and not x.startswith("•") else x for i, x in enumerate(_plain(li))]
    for key in ("images", "items", "waypoints"):
        for b in d.get(key) or []:
            out += _media(b) if key != "images" or not isinstance(b, dict) else (["[image]"] if b.get("image") else []) + _plain(b.get("caption")) + _plain(b.get("content"))
    for key in ("before", "after"):
        if isinstance(d.get(key), dict):
            out += _media(d[key])
    out += _plain(d.get("author")) + _plain(d.get("message"))
    dedup = [x for i, x in enumerate(out) if i == 0 or x != out[i - 1]]
    return {"text": dedup}


def slide_step(slide: dict) -> dict:
    d = slide.get("data") if isinstance(slide.get("data"), dict) else {}
    kind = bucket(slide.get("type", ""))
    if kind == "reading" and _has_video({k: v for k, v in d.items() if k not in ("narration",)}) and "video" in json.dumps(d).lower():
        kind = "video" if "video" in (slide.get("type") or "") or re.search(r"\.(mp4|m3u8)|youtube|vimeo", json.dumps(d), re.I) else kind
    controls = []
    for key, label in (("prompt", "instruction"), ("buttonText", "button"), ("doneText", "done button"), ("label", "label")):
        t = _text(d.get(key), 60)
        if t:
            controls.append({"label": t, "role": label})
    if d.get("canGoBack"):
        controls.append({"label": "Back", "role": "go to previous step"})
    qs = (slide.get("metadata") or {}).get("questions") or (slide.get("data") or {}).get("questions") or []
    step = {
        "type": slide.get("type"),
        "template": slide.get("templateName"),
        "what": slide.get("templateDescription") or None,
        "kind": kind,
        "title": _text(d.get("title")) or _text(d.get("content")) or _text((d.get("images") or [{}])[0].get("caption") if isinstance(d.get("images"), list) and d.get("images") else None),
        "controls": controls,
        "learnerAction": KIND_INFO[kind][0],
        "recordedVia": KIND_INFO[kind][1],
    }
    if kind == "quiz":
        step["questions"] = max(len(qs), 1)  # count only, never the answers
    if d.get("narration"):
        step["narration"] = True
    step["content"] = slide_content(slide)
    if slide.get("type") == "missing-word":  # the raw title contains the missing words: show the blanked sentence
        step["title"] = _text((step["content"].get("questions") or [""])[0]) or "Missing words"
    blob = " ".join(filter(None, [step.get("title"), _text(d.get("content"), 400), _text(d.get("subtitle"), 200)]))
    if re.search(r"\b(acknowledg|i agree|agree to|declar|confirm that i)", blob, re.I):
        step["acknowledgement"] = True
    return step


def _snapshot() -> dict:
    try:
        with open(os.path.join(_HERE, "data", "induction-structure-snapshot.json"), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {"inductions": []}


OBSERVED_FILE = os.path.join(_HERE, "data", "induction-flows-observed.json")


def _observed() -> dict:
    try:
        with open(OBSERVED_FILE, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def record_observed(flow: dict) -> None:
    """Keep a fully observed flow (metadata only, no answers) so `--all` as Abhi can show it later."""
    if not flow.get("coverage", "").startswith("full"):
        raise ValueError("only full (live) flows are recorded")
    import datetime as _dt
    data = _observed()
    data[flow["courseId"]] = {"title": flow.get("title"), "observedAs": flow.get("account"), "observedAt": _dt.date.today().isoformat(),
                              "lessons": [{k: v for k, v in l.items() if k in ("lessonId", "title", "type", "scoring", "containsSurvey", "steps")} for l in flow["lessons"]]}
    with open(OBSERVED_FILE, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, ensure_ascii=False)


def course_flow(c: MittiClient, course_id: str, title: str | None = None, library: dict | None = None, assigned: bool | None = None) -> dict:
    lib = (library or {}).get(course_id, {})
    flow: dict[str, Any] = {"courseId": course_id, "title": title or lib.get("title"), "account": c.login.name, "rules": {k: lib.get(k) for k in ("isMandatory", "isRecurring", "dueBy", "status") if k in lib}, "lessons": [], "coverage": "not observed"}
    try:
        lessons = c.hippo(f"course/{course_id}/lessons", {"versionType": "Published"}) or []
    except MittiError:
        lessons = []
    snap = next((i for i in _snapshot().get("inductions", []) if i["courseId"] == course_id), None)
    observed = 0
    rec = _observed().get(course_id) or {}
    rec_lessons = {x.get("lessonId"): x for x in rec.get("lessons", [])}
    for l in lessons:
        entry: dict[str, Any] = {"lessonId": l.get("lessonId"), "title": l.get("title"), "type": l.get("lessonType")}
        try:
            j = c.hippo("lessons/sync", {"ids": l.get("lessonId")}) or {}
            item = (j.get("items") or [None])[0]
        except MittiError:
            item = None
        if item:
            slides = sorted((item.get("configuration") or {}).get("slides") or [], key=lambda s: s.get("displayIndex") or 0)
            entry.update({"source": "live lesson metadata", "scoring": item.get("isScoringEnabled"), "containsSurvey": item.get("doesContainSurvey"), "steps": [slide_step(s) for s in slides]})
            observed += 1
        elif rec_lessons.get(l.get("lessonId"), {}).get("steps"):
            r = rec_lessons[l.get("lessonId")]
            entry.update({"source": f"live lesson metadata read as {rec.get('observedAs')} on {rec.get('observedAt')} (course assigned to that login)", "scoring": r.get("scoring"), "containsSurvey": r.get("containsSurvey"), "steps": r["steps"]})
            observed += 1
        else:
            sl = next((x for x in (snap or {}).get("lessons", []) if x.get("id") == l.get("lessonId")), None)
            if sl:
                entry.update({"source": f"structure snapshot {_snapshot().get('exploredAt', '')[:10]} (slide kinds only)", "slideCount": sl.get("slideCount"), "kinds": sl.get("kinds")})
            else:
                entry.update({"source": "not observed (slide metadata needs the course to be assigned to this account)"})
        flow["lessons"].append(entry)
    if not lessons and snap:
        flow["lessons"] = [{"lessonId": x.get("id"), "title": x.get("title"), "source": "structure snapshot (slide kinds only)", "slideCount": x.get("slideCount"), "kinds": x.get("kinds")} for x in snap.get("lessons", [])]
    total = len(flow["lessons"])
    snapped = sum(1 for x in flow["lessons"] if str(x.get("source", "")).startswith("structure"))
    flow["coverage"] = ("full (every lesson's slides from live metadata" + (f"; read as {rec.get('observedAs')} {rec.get('observedAt')})" if any(str(x.get("source", "")).startswith("live lesson metadata read as") for x in flow["lessons"]) else ")")) if total and observed == total else (f"partial: {observed}/{total} lessons live, {snapped} from snapshot kinds" if total and observed else ("structure only: slide kinds from 2026-11-18 snapshot; per-slide controls not observed (course not assigned to Abhi)" if snapped else "not observed"))
    flow["completion"] = {
        "end": "After the last lesson's exit screen the course completes when the required lessons are done" + (f" (pass mark {lib.get('percentageRequired')}%)" if lib.get("percentageRequired") else ""),
        "certificate": "Certificate issued on completion (download: GET api/user-course-certificates/{id}/download-link)",
        "acknowledgement": ("Signature slide present (see steps)" if any(st.get("kind") == "signature" for x in flow["lessons"] for st in x.get("steps", []))
                            else "Acknowledgement wording on: " + "; ".join(sorted({st.get("title") or st["type"] for x in flow["lessons"] for st in x.get("steps", []) if st.get("acknowledgement")}))[:300] if any(st.get("acknowledgement") for x in flow["lessons"] for st in x.get("steps", []))
                            else ("No acknowledgement/signature step in the observed slides" if any(x.get("steps") for x in flow["lessons"]) else "not observed")),
        "videos": sum(1 for x in flow["lessons"] for st in x.get("steps", []) if st.get("kind") == "video") if any(x.get("steps") for x in flow["lessons"]) else (sum((x.get("kinds") or {}).get("video", 0) for x in flow["lessons"]) if any(x.get("kinds") for x in flow["lessons"]) else "not observed"),
        "quizSlides": sum(1 for x in flow["lessons"] for st in x.get("steps", []) if st.get("kind") == "quiz") if any(x.get("steps") for x in flow["lessons"]) else sum((x.get("kinds") or {}).get("quiz", 0) + sum(v for k, v in (x.get("kinds") or {}).items() if k in QUIZ) for x in flow["lessons"]),
    }
    return flow


def flow_markdown(f: dict) -> str:
    out = [f"### {f.get('title')}", "", f"- Course ID: `{f['courseId']}`", f"- Coverage: **{f['coverage']}**"]
    if f.get("rules"):
        out.append("- Rules: " + ", ".join(f"{k}={v}" for k, v in f["rules"].items()))
    for i, l in enumerate(f.get("lessons", []), 1):
        out.append(f"\n**Lesson {i}: {l.get('title')}** — {l.get('source')}")
        if l.get("steps"):
            for n, s in enumerate(l["steps"], 1):
                ctl = "; ".join(f"{c['role']}: \"{c['label']}\"" for c in s.get("controls", [])) or "-"
                extra = (f" · {s['questions']} question(s)" if s.get("questions") else "") + (" · ACKNOWLEDGEMENT" if s.get("acknowledgement") else "")
                out.append(f"{n}. `{s['type']}` ({s.get('template')}) — {s['kind']}{extra}. {s.get('title') or ''} · controls: {ctl} · records via {', '.join(s['recordedVia'])}")
                cn = s.get("content") or {}
                for ln in cn.get("text") or []:
                    out.append(f"    > {ln}")
                for ln in cn.get("questions") or []:
                    out.append(f"    > **Question:** {ln}")
                if cn.get("statements"):
                    out.append("    > Statements shown (learner judges each; answers not recorded):")
                    out += [f"    > - {x}" for x in cn["statements"]]
                if cn.get("options"):
                    out.append("    > Options (declaration/survey, not graded):")
                    out += [f"    > - {x}" for x in cn["options"]]
        elif l.get("kinds"):
            out.append(f"- {l.get('slideCount')} slides: " + ", ".join(f"{k} {v}" for k, v in l["kinds"].items()) + " (per-slide controls not observed)")
    c = f.get("completion", {})
    out += ["", f"- End: {c.get('end')}", f"- Videos: {c.get('videos')} · Quiz slides: {c.get('quizSlides')}", f"- Acknowledgement: {c.get('acknowledgement')}", f"- Certificate: {c.get('certificate')}", ""]
    return "\n".join(out)
