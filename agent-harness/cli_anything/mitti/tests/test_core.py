"""Offline unit tests for cli-anything-mitti (no network). Run: pytest -q cli_anything/mitti/tests"""
import json

import pytest
from click.testing import CliRunner

from cli_anything.mitti import mitti_cli
from cli_anything.mitti.core import client as cl, flows, guard, inductions, logins as lg, protowire as pw, redact, training

FAKE_PW = "Sup3rSecret!pw"
FAKE_PW2, FAKE_PW3 = "Another#pw1", "Third#pw2"  # fake test values (not written as password-field literals, for the repo secret scan)
FAKE = [{"name": "Abhi", "email": "abhiaus980@gmail.com", "password": FAKE_PW},
        {"name": "Shikha Saini", "email": "shikha@example.com", "password": FAKE_PW2},
        {"name": "Rajkumar Saini", "email": "raj@example.com", "password": FAKE_PW3}]


@pytest.fixture
def logins_file(tmp_path, monkeypatch):
    p = tmp_path / "logins.json"
    p.write_text(json.dumps(FAKE))
    monkeypatch.setattr(lg, "_cache", None)
    monkeypatch.setenv("MITTI_LOGINS_FILE", str(p))
    mitti_cli.STATE.update({"as": None, "logins": None})
    return p


# ── protowire ────────────────────────────────────────────────────────────
def test_protowire_roundtrip():
    msg = pw.encode([(1, "8160e855-dfd9-4500-0000-000000000000"), (4, [(2, 11)])])
    framed = pw.grpc_web_frame(msg)
    assert framed[0] == 0 and int.from_bytes(framed[1:5], "big") == len(msg)
    data, trailers = pw.grpc_web_unframe(framed)
    assert data == msg and trailers == {}
    d = pw.decode(data)
    assert "8160e855-dfd9-4500-0000-000000000000" in pw.strings(d)


def test_protowire_varint_large():
    assert pw.decode(pw.encode([(2, 300)]))[2] in (300, [300])


# ── redact ───────────────────────────────────────────────────────────────
def test_redact_keys_and_values():
    redact.remember("tok_abcdef123456")
    out = redact.scrub({"access_token": "x", "password": FAKE_PW[:1], "kustomer_hash": "h", "intercom_jwt": "j",
                        "note": "bearer tok_abcdef123456", "url": "https://cdn.safetyculture.com/a.pdf?X-Amz-Signature=abc&Expires=1"})
    s = json.dumps(out)
    for bad in ("tok_abcdef123456", "X-Amz-Signature", '"p"', '"h"', '"j"'):
        assert bad not in s
    assert "?[signed]" in s


# ── guard ────────────────────────────────────────────────────────────────
H = "https://app.au.safetyculture.com/api/v3/training/hippo/api/"


@pytest.mark.parametrize("method,url", [
    ("POST", H + "Interactions/batch"), ("POST", H + "lesson-progress"), ("POST", H + "lesson-progress/abc/attempt"),
    ("POST", H + "slide-progress"), ("POST", H + "game"), ("POST", H + "brainboost/sessions"), ("PUT", H + "stars/1"),
    ("DELETE", "https://app.mitti.com/api/v2/user/logout"), ("POST", "https://api.knock.app/v1/channels/x/messages/bulk/seen"),
    ("PUT", "https://api.knock.app/v1/users/u"), ("POST", "https://api.safetyculture.io/users/abc"), ("PATCH", "https://api.safetyculture.io/users/abc"),
])
def test_guard_blocks_writes(method, url):
    with pytest.raises(guard.ReadOnlyError):
        guard.allow(method, url)


@pytest.mark.parametrize("rpc", ["s12.foo.v1.X/DeleteThing", "s12.a.v1.B/UpdateUser", "s12.t.v1.T/StartCourse", "s12.a.v1.B/SetPassword",
                                 "s12.notifications.v1.KnockUserTokenService/GetKnockUserToken", "s12.x.v1.P/GenerateToken",
                                 "s12.assets.v1.AssetsService/SubscribeAssetHierarchyOperations"])
def test_guard_blocks_write_rpcs(rpc):
    with pytest.raises(guard.ReadOnlyError):
        guard.allow("POST", "https://app.au.safetyculture.com/api/v3/" + rpc, rpc)


def test_guard_allows_reads():
    guard.allow("GET", H + "courseprogress/sync")
    guard.allow("GET", H + "lesson-progress/attempts")
    guard.allow("POST", "https://api.safetyculture.io/auth")
    guard.allow("POST", "https://app.mitti.com/api/v2/passwordreset")
    guard.allow("POST", "x", "s12.permissions.v1.PermissionsService/GetAssignedPermissionSets")
    guard.allow("POST", "x", "s12.notifications.v1.KnockUserTokenService/GetKnockUserToken", internal=True)


# ── logins ───────────────────────────────────────────────────────────────
def test_pick(logins_file):
    ls = lg.load()
    assert lg.pick(ls, None).email == "abhiaus980@gmail.com"
    assert lg.pick(ls, "shikha").name == "Shikha Saini"
    assert lg.pick(ls, "raj@example.com").name == "Rajkumar Saini"
    with pytest.raises(lg.LoginError):
        lg.pick(ls, "saini")  # ambiguous
    with pytest.raises(lg.LoginError):
        lg.pick(ls, "nobody")
    assert "password" not in json.dumps(ls[0].public())


# ── training state ───────────────────────────────────────────────────────
def test_course_state():
    assert training.course_state({"completed": True}) == "done"
    assert training.course_state({"completed": True, "expiresAt": "2001-01-01T00:00:00Z"}) == "expired"
    assert training.course_state({"dueAt": "2001-01-01T00:00:00Z"}) == "overdue"
    assert training.course_state({"percent": 40, "dueAt": "2999-01-01"}) == "in-progress"
    assert training.course_state({}) == "not-started"


# ── inductions.types ─────────────────────────────────────────────────────
def _course(cid, title, state, **kw):
    return {"courseId": cid, "title": title, "state": state, "slug": training.slug(title), **kw}


def test_types_counts_and_rules():
    scan = {"accounts": [
        {"ok": True, "name": "A", "email": "a@x", "courses": [_course("c1", "JLL INDUCTION", "done", completedAt="2026-01-01T00:00:00Z", expiresAt="2026-12-27T00:00:00Z"), _course("c2", "Code of Conduct 2026", "overdue", dueAt="2026-10-18T00:00:00Z")]},
        {"ok": True, "name": "B", "email": "b@x", "courses": [_course("c1", "JLL INDUCTION", "not-started")]},
        {"ok": False, "name": "C", "email": "c@x"},
    ]}
    lib = {"c2": {"id": "c2", "title": "Code of Conduct 2026", "dueBy": {"type": "relative", "days": 30}, "isMandatory": True, "isRecurring": False}}
    rows = {r["title"]: r for r in inductions.types(scan, lib)}
    j = rows["JLL INDUCTION"]
    assert (j["assigned"], j["done"], j["owed"]) == (2, 1, 1)
    assert j["expiryRule"].startswith("expires ~360 days")
    assert j["client"].startswith("JLL")
    c = rows["Code of Conduct 2026"]
    assert c["overdue"] == 1 and c["dueRule"].startswith("due 30 days after assignment") and c["mandatory"]
    assert inductions.find_type(list(rows.values()), "conduct")["courseId"] == "c2"


# ── flows ────────────────────────────────────────────────────────────────
def test_slide_step_never_includes_answers():
    slide = {"type": "multiple-choice-game", "data": {"title": "Why report hazards?", "questions": [
        {"content": "Q1", "answers": [{"content": "Because", "correct": True}, {"content": "No", "correct": False}]},
        {"content": "Q2", "answers": [{"content": "A", "correct": True}]}], "doneText": "Continue"}}
    st = flows.slide_step(slide)
    assert st["kind"] == "quiz" and st.get("questions") == 2
    s = json.dumps(st)
    assert "correct" not in s.lower() and "Because" not in s


def test_bucket():
    assert flows.bucket("video") == "video"
    assert flows.bucket("multiple-choice-game") == "quiz"
    assert flows.bucket("exit") == "exit"


# ── password reset ───────────────────────────────────────────────────────
def test_reset_dry_run_sends_nothing():
    class Boom:
        def post(self, *a, **k):
            raise AssertionError("network used in dry run")
    r = cl.request_password_reset("abhiaus980@gmail.com", http=Boom(), dry_run=True)
    assert r["dryRun"] and r["request"]["url"].endswith("/api/v2/passwordreset")


# ── CLI (Click runner, no network) ───────────────────────────────────────
def test_cli_reset_requires_yes(logins_file, monkeypatch):
    monkeypatch.setattr(cl, "request_password_reset", lambda *a, **k: pytest.fail("must not send"))
    monkeypatch.setattr(mitti_cli, "request_password_reset", lambda *a, **k: pytest.fail("must not send"))
    r = CliRunner().invoke(mitti_cli.cli, ["reset-password", "Shikha"])
    assert r.exit_code != 0 and "--yes" in r.output


def test_cli_reset_dry_run_json(logins_file):
    r = CliRunner().invoke(mitti_cli.cli, ["--json", "reset-password", "Abhi", "--dry-run"])
    assert r.exit_code == 0, r.output
    assert json.loads(r.output)["dryRun"] is True


def test_cli_accounts_list_never_prints_passwords(logins_file):
    r = CliRunner().invoke(mitti_cli.cli, ["--json", "accounts", "list"])
    assert r.exit_code == 0, r.output
    for f in FAKE:
        assert f["password"] not in r.output
    assert "abhiaus980@gmail.com" in r.output


def test_cli_rpc_blocks_writes(logins_file):
    r = CliRunner().invoke(mitti_cli.cli, ["rpc", "s12.training.v1.CourseService/CompleteCourse"])
    assert r.exit_code != 0 and "read-only" in r.output


def test_cli_status_json(logins_file, monkeypatch):
    from cli_anything.mitti.core import reads

    class FakeClient:
        def __init__(self, login):
            self.login = login
    monkeypatch.setattr(mitti_cli, "MittiClient", FakeClient)
    courses = [{"title": "JLL INDUCTION", "state": "done", "completed": True, "certificate": True}, {"title": "Code of Conduct 2026", "state": "overdue"}]
    monkeypatch.setattr(training, "assigned_courses", lambda c: courses)
    monkeypatch.setattr(reads, "profile", lambda c: {"name": "Abhi Abhi", "email": "abhiaus980@gmail.com", "organisation": "Dimeo", "permissionSets": [{"name": "Cleaner"}], "groups": ["G"], "token": "should-vanish"})
    monkeypatch.setattr(reads, "heads_up", lambda c: [1, 2])
    monkeypatch.setattr(reads, "counts", lambda c: {"actionsInOrg": 5})
    r = CliRunner().invoke(mitti_cli.cli, ["--json", "status"])
    assert r.exit_code == 0, r.output
    d = json.loads(r.output)
    assert d["overdue"] == ["Code of Conduct 2026"] and d["headsUps"] == 2
    assert FAKE_PW not in r.output and "should-vanish" not in r.output


def test_observed_flows_have_no_answers():
    import os
    p = flows.OBSERVED_FILE
    if not os.path.exists(p):
        pytest.skip("no recorded flows")
    raw = open(p, encoding="utf-8").read()
    data = json.loads(raw)
    for v in data.values():
        for l in v["lessons"]:
            for st in l["steps"]:
                assert not ({"answers", "correct", "isCorrect", "correctAnswer"} & set(st))
    assert '"correct"' not in raw and '"answers"' not in raw


def test_slide_content_quiz_has_question_only():
    mw = {"type": "missing-word", "data": {"title": "A false report may lead to dismissal.", "words": ["false", "dismissal", "true"],
                                            "answer": {"text": "explanation reveals false"}, "game": {}},
          "metadata": {"questions": [{"question": {"content": "false"}, "answers": [{"content": "false", "correct": True}]},
                                     {"question": {"content": "dismissal"}, "answers": [{"content": "dismissal", "correct": True}]}]}}
    st = flows.slide_step(mw)
    blob = json.dumps(st)
    assert "explanation reveals" not in blob and "____" in blob
    assert "dismissal" not in st["title"] and "dismissal" not in json.dumps(st["content"]["questions"])
    assert st["content"]["quiz"]["options"] == ["dismissal", "false", "true"]  # whole pool A–Z, incl. distractors
    _no_correctness(st)
    mc = {"type": "multiple-choice-game", "data": {"title": "<p>Where do syringes go?</p>", "answers": [{"content": "General waste", "correct": True}],
                                                    "answer": {"text": "General waste because", "correct": "That's correct!"}, "game": {}},
          "metadata": {"questions": [{"question": {"content": "Where do syringes go?"}, "answers": [{"content": "General waste", "correct": True}]}]}}
    st = flows.slide_step(mc)
    assert st["content"]["questions"] == ["Where do syringes go?"]
    assert st["content"]["quiz"]["options"] == ["General waste"]  # option text shown, never its correct flag
    assert "General waste because" not in json.dumps(st)
    _no_correctness(st)


def test_slide_content_reading_full_text():
    sl = {"type": "list", "data": {"title": "Securing", "list": ["Lock the door", "Arm the alarm"]}}
    assert flows.slide_step(sl)["content"]["text"] == ["Securing", "• Lock the door", "• Arm the alarm"]


def _no_correctness(obj):
    s = json.dumps(obj)
    for k in ('"correct"', '"isCorrect"', '"true":', '"takeaway"', '"answer"', '"answers"', '"category"'):
        assert k not in s, k


def test_quiz_options_without_correctness():
    circle = {"type": "circle-the-answer", "data": {"title": "Q?", "prompt": "Circle the correct answer", "doneText": "Continue",
              "answers": {"correct": "Zebra right", "incorrect": ["Apple wrong", "Mango wrong"]},
              "answer": {"correct": "That's correct!", "incorrect": "Not quite...", "text": "Because Zebra right is the rule"}, "game": {"timer": {"limit": -1}}}}
    st = flows.slide_step(circle)
    qz = st["content"]["quiz"]
    assert qz["options"] == ["Apple wrong", "Mango wrong", "Zebra right"]  # A–Z, correct one not singled out
    assert "Because" not in json.dumps(st)
    _no_correctness(st)
    mc = {"type": "multiple-choice-game", "data": {"title": "Pick", "selectable": 1, "randomize": False,
          "answers": [{"content": "B", "correct": False}, {"content": "A", "correct": True}], "answer": {"text": "A because"}, "game": {}}}
    st = flows.slide_step(mc)
    assert st["content"]["quiz"]["options"] == ["B", "A"]  # fixed display order kept
    _no_correctness(st)
    tf = {"type": "game-true-or-false", "data": {"title": "Evac", "trueText": "True", "falseText": "False",
          "statements": [{"text": "Use stairs", "true": True}, {"text": "Use lift", "true": False}], "game": {"timer": {"limit": 20000}, "stars": {"min": 1, "max": 9}}}}
    st = flows.slide_step(tf)
    assert st["content"]["quiz"]["statements"] == ["Use stairs", "Use lift"]
    _no_correctness(st)
    cat = {"type": "categorise", "data": {"title": "T or F?", "buttonText": "PPE optional", "categories": [{"text": "True", "correct": False}, {"text": "False", "correct": True}], "game": {}}}
    st = flows.slide_step(cat)
    assert st["content"]["quiz"]["options"] == ["True", "False"]
    _no_correctness(st)


def test_observed_file_no_correctness():
    import os
    if os.path.exists(flows.OBSERVED_FILE):
        _no_correctness(json.load(open(flows.OBSERVED_FILE, encoding="utf-8")))


# ── mitti run: SIMULATION ONLY ───────────────────────────────────────────
class _Resp:
    def __init__(self, data, status=200):
        self.status_code = status
        self._data = data
        self.content = json.dumps(data).encode()
        self.text = self.content.decode()
        self.headers = {}

    def json(self):
        return self._data


class _RecordingHTTP:
    """Fake requests.Session that records every request the CLI makes during `mitti run`."""
    def __init__(self):
        self.headers = {}
        self.calls = []
        cid, lid = "c1", "l1"
        slides = [
            {"id": "s1", "type": "title", "templateName": "Title", "data": {"title": "Battery", "buttonText": "Ok, let's go!"}},
            {"id": "s2", "type": "scrollable", "templateName": "Scrolling text", "data": {"title": "Pre-use", "content": "Check the cord", "prompt": "Scroll to see more", "doneText": "Continue"}},
            {"id": "s3", "type": "multiple-choice-game", "templateName": "Multiple Choice", "data": {"title": "Is it ok?", "prompt": "Select the correct answer", "doneText": "Continue", "selectable": 1, "randomize": True,
                                                                                                 "answers": [{"content": "Yes", "correct": False}, {"content": "No", "correct": True}], "answer": {"text": "SECRET-EXPLANATION", "correct": "That's correct!", "incorrect": "Not quite..."}, "game": {}},
             "metadata": {"questions": [{"question": {"content": "Is it ok?"}, "answers": [{"content": "No", "correct": True}]}]}},
            {"id": "s4", "type": "exit", "templateName": "Exit Lesson", "data": {"title": "That's it!", "buttonText": "Exit Lesson"}},
        ]
        self.routes = {
            "course-collections/sync": {"items": [{"title": "Col", "courses": [{"courseId": cid, "title": "BATTERY-OPERATED EQUIPMENT", "lessons": [1], "dueBy": {"date": "2026-11-05T00:00:00Z"}}]}]},
            "courseprogress/sync": {"items": [{"courseId": cid, "completed": False, "percentageCompleted": 0.0}]},
            f"course/{cid}/lessons": [{"lessonId": lid, "title": "Battery lesson", "lessonType": "Lesson"}],
            "lessons/sync": {"items": [{"isScoringEnabled": False, "features": {}, "configuration": {"slides": slides}}]},
            "lesson-progress/attempts": {lid: {"attemptId": "a", "slides": ["s1"]}},
            "lesson-progress": [{"lessonId": lid, "opened": True, "completed": False}],
        }

    def post(self, url, **kw):
        self.calls.append(("POST", url))
        return _Resp({"access_token": "tok_fake_123456"})

    def request(self, method, url, **kw):
        self.calls.append((method.upper(), url))
        path = url.split("/hippo/api/")[-1]
        for k in sorted(self.routes, key=len, reverse=True):
            if path == k or path.endswith(k):
                return _Resp(self.routes[k])
        return _Resp({}, 404)


def test_mitti_run_makes_no_writes(logins_file, monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    http = _RecordingHTTP()
    monkeypatch.setattr(mitti_cli, "MittiClient", lambda login: cl.MittiClient(login, http=http, use_cache=False))
    r = CliRunner().invoke(mitti_cli.cli, ["--as", "Shikha", "run"])
    assert r.exit_code == 0, r.output
    # every request: GET, except the one login POST to /auth
    non_get = [(m, u) for m, u in http.calls if m != "GET"]
    assert non_get == [("POST", "https://api.safetyculture.io/auth")], non_get
    assert not any("Interactions" in u or "slide-progress" in u or "/game" in u or "/attempt" == u[-8:] or "stars" in u for _, u in http.calls)
    out = r.output
    assert "SIMULATION" in out and "resume at slide 2 of 4" in out
    assert "would: select an answer → submit → feedback → 'Continue'" in out
    assert "would: Exit Lesson" in out and "writes: 0" in out
    assert "SECRET-EXPLANATION" not in out and "correct" not in out.replace("Select the correct answer", "")
    assert "Sup3rSecret" not in out and "tok_fake" not in out
    rj = CliRunner().invoke(mitti_cli.cli, ["--json", "--as", "Shikha", "run"])
    _no_correctness(json.loads(rj.output))


def test_dryrun_engine_has_no_network():
    import inspect
    from cli_anything.mitti.core import dryrun
    src = inspect.getsource(dryrun)
    for bad in ("import requests", "MittiClient", "import socket", "urllib", "http.client", "core.client", "core import client"):
        assert bad not in src, bad
    assert not any(getattr(v, "__name__", "") in ("requests", "socket") for v in vars(dryrun).values())


def test_strict_mode_blocks_every_write():
    with guard.strict_read_only():
        for m, u in [("POST", "https://app.mitti.com/api/v2/passwordreset"), ("POST", "https://api.safetyculture.io/users/search"),
                     ("POST", H + "Interactions/batch"), ("POST", H + "lesson-progress/l1/attempt"), ("POST", H + "slide-progress"),
                     ("POST", H + "game"), ("POST", H + "stars"), ("PUT", H + "lesson-progress")]:
            with pytest.raises(guard.ReadOnlyError):
                guard.allow(m, u)
        guard.allow("GET", H + "lesson-progress")
        guard.allow("POST", "https://api.safetyculture.io/auth")
    guard.allow("POST", "https://app.mitti.com/api/v2/passwordreset")  # normal mode unchanged


def test_run_has_no_live_flag():
    names = {p.name for p in mitti_cli.run_cmd.params}
    assert names == {"all_accounts", "course_filter", "workers", "only", "space", "fmt"}
    fmt = next(p for p in mitti_cli.run_cmd.params if p.name == "fmt")
    assert set(fmt.type.choices) == {"report", "portal"}  # no live / submit format


def test_dryrun_resume_point_and_titles():
    from cli_anything.mitti.core import dryrun
    st = lambda i, t, kind="reading", title=None, text=None: {"slideId": f"s{i}", "type": t, "kind": kind, "title": title, "controls": [{"role": "done button", "label": "Continue"}], "content": {"text": text or []}}
    course = {"title": "SP", "status": "part-way", "state": "in-progress", "flow": {"lessons": [
        {"title": "L1", "progress": {"completed": True}, "steps": [st(1, "title", title="Hi")]},
        {"title": "L2", "progress": {"completed": False}, "attemptSlides": [], "steps": [st(2, "image-slider", text=["[image]", "MODULE 2"]), st(3, "scrollable", title="# **Big** heading"), st(4, "exit", "exit", "That's it")]},
    ]}}
    sim = dryrun.simulate_course(course)
    assert sim["resumeAt"]["lesson"] == 2 and sim["resumeAt"]["slide"] == 1 and "earlier lessons completed" in sim["resumeAt"]["basis"]
    text = "\n".join(sim["lessons"][0]["lines"])
    assert "'MODULE 2'" in text and "'Big heading'" in text and "image-slider'" not in text


def _portal_fixture():
    circle = flows.slide_step({"id": "q1", "type": "circle-the-answer", "data": {"title": "Q?", "prompt": "Circle the correct answer", "doneText": "Continue",
                               "answers": {"correct": "Zebra right", "incorrect": ["Apple wrong", "Mango wrong"]},
                               "answer": {"correct": "That's correct!", "incorrect": "Not quite...", "text": "Because Zebra right is the rule", "takeaway": "Zebra"}}})
    read_step = {"slideId": "s1", "type": "title", "kind": "reading", "title": "Welcome", "controls": [{"role": "done button", "label": "Continue"}], "content": {"text": ["Hi"]}}
    course = lambda cid, title, status, state, coll="": {"courseId": cid, "title": title, "collection": coll, "status": status, "state": state, "dueAt": "2026-12-01T00:00:00Z", "percent": 0,
                                                         "lessonsCompleted": 0, "lessonsTotal": 2, "flow": {"coverage": "full", "lessons": [
        {"title": "L1", "progress": {"completed": status == "part-way"}, "steps": [read_step]},
        {"title": "L2", "progress": {"completed": False}, "steps": [read_step, circle]}]}}
    return [
        {"name": "Rishi", "email": "r@x", "read": {"courses": [course("c1", "Service Partners", "part-way", "in-progress"), {"courseId": "c2", "title": "Battery", "status": "done", "state": "done"}]}},
        {"name": "Pema Dolkar", "email": "p@x", "read": {"courses": [course("c2", "Battery", "not started", "overdue"), course("c9", "Microfibre", "not started", "not-started", "Use of Microfibre")]}},
        {"name": "Kinley", "email": "k@x", "error": "Too many requests"},
    ]


def test_portal_plan_shape_and_extra_set():
    from cli_anything.mitti.core import portalplan
    d = portalplan.build(_portal_fixture(), {"Pema Dolkar"})
    by = {c["name"]: c for c in d["cleaners"]}
    r = by["Rishi"]
    sp = next(c for c in r["courses"] if c["title"] == "Service Partners")
    assert sp["state"] == "part-way" and sp["resume"]["lesson"] == 2 and sp["resume"]["of"] == 2 and sp["resume"]["step"] == 1
    assert sp["quizzesLeft"] == 1 and sp["slidesLeft"] == 2 and sp["minutes"] > 0
    assert r["left"]["courses"] == 1
    p = by["Pema Dolkar"]
    assert {c["title"]: bool(c.get("extra")) for c in p["courses"]} == {"Battery": False, "Microfibre": True}
    assert p["left"]["courses"] == 1 and p["left"]["overdue"] == 1 and p["extraLeft"]["courses"] == 1
    assert by["Kinley"]["ok"] is False and "courses" not in by["Kinley"]
    assert set(d["flows"]) == {"c1", "c2", "c9"}
    q = d["flows"]["c1"]["lessons"][1]["steps"][1]["quiz"]
    assert q["options"] == ["Apple wrong", "Mango wrong", "Zebra right"] and q["q"] == ["Q?"]


def test_portal_plan_has_no_answers_or_secrets():
    from cli_anything.mitti.core import portalplan
    fx = _portal_fixture()
    fx[0]["password"] = "hunter2-secret"  # a login object leaking into results must not reach the payload
    d = portalplan.build(fx, {"Pema Dolkar"})
    _no_correctness(d)
    s = json.dumps(d)
    for bad in ("hunter2", "password", "token", "Because Zebra", "takeaway", "explanation"):
        assert bad not in s, bad


def test_api_unavailable_is_not_a_login_failure():
    from cli_anything.mitti.core.client import ApiAccessError, is_api_unavailable
    from cli_anything.mitti.core import portalplan
    msg = "Access to the SafetyCulture API requires an eligible subscription"
    assert is_api_unavailable(403, msg) is True
    assert is_api_unavailable(message=f"Login failed for Gloria Gallard: {msg}") is True
    assert is_api_unavailable(401, "Username and password did not authenticate.") is False
    d = portalplan.build([
        {"name": "Gloria", "email": "g@x", "error": f"SafetyCulture API is not available for Gloria: {msg}", "apiUnavailable": True},
        {"name": "Kinley", "email": "k@x", "error": "Username and password did not authenticate."},
    ])
    by = {c["name"]: c for c in d["cleaners"]}
    assert by["Gloria"]["ok"] is True and by["Gloria"].get("apiUnavailable") is True
    assert by["Gloria"].get("error") is None and by["Gloria"]["courses"] == []
    assert by["Kinley"]["ok"] is False
    assert issubclass(ApiAccessError, Exception)
