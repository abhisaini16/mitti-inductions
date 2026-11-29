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



def _az(xs: list[str]) -> list[str]:
    out = []
    for x in xs:
        if x and x not in out:
            out.append(x)
    return sorted(out, key=lambda v: v.lower())


def _flat(v: Any) -> str:
    return " ".join(_plain(v)) if isinstance(v, str) else ""


# How each scored template is operated, from the template itself (EdApp/SafetyCulture Training player).
# The post-submit screen layout is not in lesson metadata, so it is described generically and marked "not observed".
QUIZ_TEMPLATES = {
    "multiple-choice-game": ("single or multi select (tap options)", "{how}"),
    "circle-the-answer": ("circle one (tap the phrase to circle it)", "Tap one phrase to circle it; the choice is checked straight away (not observed)"),
    "chat": ("pick one reply (chat bubbles)", "Read the incoming chat message, then tap one reply bubble; it is checked straight away (not observed)"),
    "categorise": ("drag into a category", "Drag the statement card into one of the categories; checked on drop (not observed)"),
    "drag-to-match": ("drag each item into a bin", "Drag every item into one of the bins; checked as items are dropped or when all are placed (not observed)"),
    "connect": ("draw lines between pairs", "Draw a line from each left-hand term to a right-hand description; checked when all are connected (not observed)"),
    "game-true-or-false": ("swipe left/right per statement (timed)", "Tap to start, then swipe each statement card to the left or right label before the timer runs out"),
    "missing-word": ("fill blanks from a word pool", "Drag words from the pool into each blank in the sentence; checked when all blanks are filled (not observed)"),
}


def quiz_detail(slide: dict, lesson: dict | None = None) -> dict:
    """Everything a learner sees and does on a scored slide — options in display order where the metadata fixes it,
    otherwise A–Z — and never which option is correct, scoring keys, or explanation text."""
    d = slide.get("data") if isinstance(slide.get("data"), dict) else {}
    t = slide.get("type") or ""
    sel, how = QUIZ_TEMPLATES.get(t, ("interactive", "Interact with the slide as instructed (not observed)"))
    q: dict[str, Any] = {"selection": sel, "instruction": _flat(d.get("prompt")) or None}
    note = None
    if t == "multiple-choice-game":
        n = d.get("selectable") or 1
        nopt = len([a for a in d.get("answers") or [] if isinstance(a, dict)])
        q["selection"] = "single select" if n == 1 else (f"multi select (any that apply, up to {min(n, nopt)})")
        opts = [_flat(a.get("content")) or ("[image]" if a.get("content") else "") for a in d.get("answers") or [] if isinstance(a, dict)]
        if d.get("randomize"):
            q["options"], note = _az(opts), "the player shuffles these on screen (randomize=on); listed A–Z"
        else:
            q["options"], note = [o for o in opts if o], "fixed display order (randomize=off)"
        how = ("Tap one option; a single-select answer is checked as soon as it is tapped (template behaviour, not observed)" if n == 1
               else "Tap every option that applies (tap again to deselect), then confirm with the player's submit control — its label is not in the metadata (not observed)")
    elif t in ("circle-the-answer", "chat"):
        a = d.get("answers") or {}
        opts = ([a.get("correct")] if isinstance(a, dict) and a.get("correct") else []) + (list(a.get("incorrect") or []) if isinstance(a, dict) else [])
        q["options"], note = _az([_flat(o) for o in opts if isinstance(o, str)]), "display order is set by the player, not stored; listed A–Z"
        if t == "chat" and isinstance(d.get("message"), dict):
            m = d["message"]
            q["chat"] = {"sender": _flat(m.get("sender")), "responder": _flat(m.get("responder")), "message": _flat(m.get("content"))}
    elif t == "categorise":
        q["options"] = [_flat(c.get("text")) for c in d.get("categories") or [] if isinstance(c, dict) and _flat(c.get("text"))]
        note = "categories in on-screen order"
        if _flat(d.get("buttonText")):
            q["card"] = _flat(d.get("buttonText"))
    elif t == "drag-to-match":
        q["items"] = _az([_flat((mq.get("question") or {}).get("content")) for mq in (slide.get("metadata") or {}).get("questions") or []])
        q["options"], note = [_flat(x.get("name")) for x in d.get("list") or [] if isinstance(x, dict) and _flat(x.get("name"))], "bins in on-screen order; items listed A–Z (player order not stored)"
        q["wrongDropsBounceBack"] = bool(d.get("reject"))
    elif t == "connect":
        pairs = [p for p in d.get("pairs") or [] if isinstance(p, dict)]
        q["left"] = [_flat(p.get("left")) for p in pairs]
        q["options"], note = _az([_flat(p.get("right")) for p in pairs]), "right-hand descriptions listed A–Z (on-screen order not stored)"
    elif t == "game-true-or-false":
        q["swipeLabels"] = [x for x in (_flat(d.get("falseText")), _flat(d.get("trueText"))) if x]
        q["statements"] = [_flat(x.get("text")) for x in d.get("statements") or [] if isinstance(x, dict)]
        q["intro"] = _flat(d.get("description")) or None
        q["options"], note = q["swipeLabels"], "each statement card is swiped to one of these labels"
    elif t == "missing-word":
        mq = (slide.get("metadata") or {}).get("questions") or []
        q["blanks"] = len(mq) or None
        q["options"], note = _az([_flat(w) for w in d.get("words") or [] if isinstance(w, str)]), "word pool listed A–Z (includes distractors)"
    q["optionsOrder"] = note
    g = d.get("game") or {}
    tm = (g.get("timer") or {}) if isinstance(g, dict) else {}
    lim = tm.get("limit")
    q["timer"] = "none" if lim in (None, -1, -1.0) or tm.get("isDisabled") else f"{int(lim) // 1000}s" + (f" (then '{_flat(tm.get('out-of-time-prompt'))}')" if tm.get("out-of-time-prompt") else "")
    if isinstance(g, dict) and isinstance(g.get("stars"), dict):
        q["starsPoints"] = f"{g['stars'].get('min')}–{g['stars'].get('max')} points by speed"
    cc = d.get("challenge_configuration") or {}
    if cc.get("weighting") is not None:
        q["weighting"] = cc.get("weighting")
    fb = d.get("answer") if isinstance(d.get("answer"), dict) else {}
    heads = [x for x in (_flat(fb.get("correct")), _flat(fb.get("incorrect"))) if x]
    q["feedback"] = {
        "headings": {"right": _flat(fb.get("correct")) or None, "wrong": _flat(fb.get("incorrect")) or None} if heads else None,
        "explanation": "an explanation/takeaway panel exists (text withheld: it reveals the answer)" if (_flat(fb.get("text")) or _flat(fb.get("takeaway"))) else "none in metadata",
    }
    done = _flat(d.get("doneText")) or "Continue"
    q["sequence"] = [
        f"1. Read the question{(' and instruction “' + q['instruction'] + '”') if q.get('instruction') else ''}.",
        f"2. {how}.",
        "3. Feedback screen: " + (f"heading “{q['feedback']['headings']['right']}” when right / “{q['feedback']['headings']['wrong']}” when wrong" if heads else "right/wrong indication") + ("; explanation panel shown (withheld here)" if q["feedback"]["explanation"].startswith("an") else "") + " — exact layout not observed (no attempt was made).",
        f"4. Tap “{done}” to go to the next slide (right or wrong).",
    ]
    q["retry"] = "No per-question retry in metadata; a wrong answer still moves on (template behaviour, not observed). The whole lesson can be replayed."
    return q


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
            return {"questions": [sentence] if sentence else [], "quiz": quiz_detail(slide)}
        qs = list(head)
        if t in ("game-true-or-false", "drag-to-match", "chat", "connect"):
            items = [x for m in meta_q for x in _plain(m)]
            if t in ("game-true-or-false", "drag-to-match"):
                return {"questions": qs, "quiz": quiz_detail(slide)}
            if t == "chat":
                items = []
            qs += [x for x in items if x not in qs]
        return {"questions": [q for q in qs if q], "quiz": quiz_detail(slide)}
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
        "slideId": slide.get("id"),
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
                              "lessons": [{k: v for k, v in l.items() if k in ("lessonId", "title", "type", "scoring", "containsSurvey", "rules", "steps")} for l in flow["lessons"]]}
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
            ar = (item.get("features") or {}).get("attemptRestrictionApiResource") or {}
            entry.update({"source": "live lesson metadata", "scoring": item.get("isScoringEnabled"), "containsSurvey": item.get("doesContainSurvey"),
                          "rules": {"scoringEnabled": item.get("isScoringEnabled"), "totalStars": item.get("totalStars"), "starsEnabled": (item.get("features") or {}).get("areStarsEnabled"),
                                    "resetCourseAfterAttempts": ar.get("resetCourseOnNumberAttempts"), "lockOnCompletion": ar.get("shouldLockOnCompletion"), "lockIntervalMin": ar.get("lockIntervalMin"),
                                    "prerequisites": [p.get("title") for p in item.get("prerequisitesWithTitle") or [] if isinstance(p, dict)]},
                          "steps": [slide_step(s) for s in slides]})
            observed += 1
        elif rec_lessons.get(l.get("lessonId"), {}).get("steps"):
            r = rec_lessons[l.get("lessonId")]
            entry.update({"source": f"live lesson metadata read as {rec.get('observedAs')} on {rec.get('observedAt')} (course assigned to that login)", "scoring": r.get("scoring"), "containsSurvey": r.get("containsSurvey"), "rules": r.get("rules"), "steps": r["steps"]})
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
        if l.get("rules"):
            r = l["rules"]
            out.append(f"- Lesson rules: scoring {'on' if r.get('scoringEnabled') else 'off (isScoringEnabled=false)'} · stars {r.get('totalStars')} · attempts: " + ("unlimited replays (no reset/lock configured)" if not r.get("resetCourseAfterAttempts") and not r.get("lockOnCompletion") and not r.get("lockIntervalMin") else f"reset after {r.get('resetCourseAfterAttempts')}, lock on completion {r.get('lockOnCompletion')}, lock interval {r.get('lockIntervalMin')} min") + (f" · prerequisites: {', '.join(r['prerequisites'])}" if r.get("prerequisites") else ""))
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
                qz = cn.get("quiz")
                if qz:
                    out.append(f"    > *Selection:* {qz['selection']}" + (f" · *instruction:* “{qz['instruction']}”" if qz.get("instruction") else "") + f" · *timer:* {qz.get('timer')}" + (f" · *weighting:* {qz['weighting']}" if qz.get("weighting") is not None else "") + (f" · *points:* {qz['starsPoints']}" if qz.get("starsPoints") else ""))
                    if qz.get("chat"):
                        out.append(f"    > *Chat:* {qz['chat'].get('sender') or 'Sender'}: “{qz['chat'].get('message')}”")
                    if qz.get("intro"):
                        out.append(f"    > *Intro:* {qz['intro']}")
                    if qz.get("card"):
                        out.append(f"    > *Statement card:* {qz['card']}")
                    if qz.get("left"):
                        out.append("    > *Left-hand terms:* " + " · ".join(qz["left"]))
                    if qz.get("items"):
                        out.append("    > *Items to place:* " + " · ".join(qz["items"]))
                    if qz.get("statements"):
                        out.append("    > *Statements (one card each):*")
                        out += [f"    > - {x}" for x in qz["statements"]]
                    if qz.get("blanks"):
                        out.append(f"    > *Blanks:* {qz['blanks']}")
                    if qz.get("options"):
                        out.append(f"    > *Options* ({qz.get('optionsOrder')}; no correctness shown):")
                        out += [f"    > - {x}" for x in qz["options"]]
                    if "wrongDropsBounceBack" in qz:
                        out.append(f"    > *Wrong drops bounce back:* {'yes' if qz['wrongDropsBounceBack'] else 'no'}")
                    out.append("    > *Sequence:* " + " ".join(qz["sequence"]))
                    out.append(f"    > *Retry:* {qz['retry']}")
                if cn.get("options"):
                    out.append("    > Options (declaration/survey, not graded):")
                    out += [f"    > - {x}" for x in cn["options"]]
        elif l.get("kinds"):
            out.append(f"- {l.get('slideCount')} slides: " + ", ".join(f"{k} {v}" for k, v in l["kinds"].items()) + " (per-slide controls not observed)")
    c = f.get("completion", {})
    out += ["", f"- End: {c.get('end')}", f"- Videos: {c.get('videos')} · Quiz slides: {c.get('quizSlides')}", f"- Acknowledgement: {c.get('acknowledgement')}", f"- Certificate: {c.get('certificate')}", ""]
    return "\n".join(out)
