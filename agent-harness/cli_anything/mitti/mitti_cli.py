"""cli-anything-mitti — agent-native, read-only CLI for Mitti (app.mitti.com).

Built with the CLI-Anything harness methodology (https://github.com/HKUDS/CLI-Anything):
Click command groups per app area, a root --json flag, and a REPL (ReplSkin) when run with no command.
Read-only plus one allowed write: requesting a password-reset email. It never starts, answers or
completes training, and never prints passwords or tokens.
"""
from __future__ import annotations

import os
import shlex
import time

import click

from cli_anything.mitti import __version__
from cli_anything.mitti.core import flows, inductions as ind, logins as lg, reads, training
from cli_anything.mitti.core.client import ApiAccessError, AuthError, MittiClient, MittiError, is_api_unavailable, request_password_reset
from cli_anything.mitti.core.guard import ReadOnlyError
import cli_anything.mitti.utils.output as o

STATE: dict = {"as": None, "logins": None}


def _logins():
    return lg.load(STATE["logins"])


def _client(who: str | None = None) -> MittiClient:
    return MittiClient(lg.pick(_logins(), who or STATE["as"]))


def _run(fn):
    """Uniform error handling: auth/read errors become clean messages, never tracebacks with secrets."""
    try:
        return fn()
    except (AuthError, MittiError, lg.LoginError, ReadOnlyError, LookupError) as e:
        o.err(str(e))


# ── root ──────────────────────────────────────────────────────────────────
@click.group(invoke_without_command=True)
@click.option("--json", "use_json", is_flag=True, help="Machine-readable JSON output.")
@click.option("--as", "as_", metavar="CLEANER|EMAIL", help="Which Mitti login to use (default: Abhi).")
@click.option("--logins", "logins_file", metavar="FILE", help="Logins JSON file (default: mitti-logins secret).")
@click.version_option(__version__, prog_name="cli-anything-mitti")
@click.pass_context
def cli(ctx, use_json, as_, logins_file):
    """Read-only Mitti CLI. Run with no command for the interactive REPL."""
    o.USE_JSON = use_json
    if as_:
        STATE["as"] = as_
    if logins_file:
        STATE["logins"] = logins_file
    if ctx.invoked_subcommand is None:
        _repl()


def main():
    cli()


# ── run (SIMULATION ONLY) ─────────────────────────────────────────────────
@cli.command("run")
@click.option("--all", "all_accounts", is_flag=True, help="Every login on file (otherwise --as / default Abhi).")
@click.option("--course", "course_filter", help="Only courses whose title contains this text (or a course id).")
@click.option("--workers", default=4, show_default=True, help="Parallel accounts with --all (ignored when --space is set).")
@click.option("--only", "only", help="With --all: comma-separated login names/emails to include (others skipped).")
@click.option("--space", type=float, default=0.0, help="With --all: run accounts one by one, this many seconds apart.")
@click.option("--format", "fmt", type=click.Choice(["report", "portal"]), default="report", help="portal = snapshot for the CBR Master Portal (JSON).")
def run_cmd(all_accounts, course_filter, workers, only, space, fmt):
    """SIMULATION: log in, check every assigned course, and dry-run the remaining slides of incomplete ones.

    Read phase is GET-only under a strict guard; the walkthrough is offline (no HTTP client) and never picks,
    submits or reveals an answer. There is no live mode."""
    from concurrent.futures import ThreadPoolExecutor
    from cli_anything.mitti.core import dryrun, portalplan, runplan

    def read_one(login):
        try:
            return {"name": login.name, "email": login.email, "read": runplan.collect(MittiClient(login), course_filter)}
        except ApiAccessError as e:
            return {"name": login.name, "email": login.email, "error": str(e), "apiUnavailable": True}
        except (AuthError, MittiError) as e:
            if is_api_unavailable(getattr(e, "status", None), str(e)):
                return {"name": login.name, "email": login.email, "error": str(e), "apiUnavailable": True}
            return {"name": login.name, "email": login.email, "error": str(e)}

    def go():
        logins = _logins() if all_accounts else [lg.pick(_logins(), STATE["as"])]
        if only:
            want = {x.strip().lower() for x in only.split(",") if x.strip()}
            logins = [l for l in logins if l.name.lower() in want or l.email.lower() in want]
        if space > 0:
            reads_ = []
            for i, l in enumerate(logins):
                if i:
                    time.sleep(space)
                reads_.append(read_one(l))
        else:
            with ThreadPoolExecutor(max(1, min(workers, len(logins) or 1))) as ex:
                reads_ = list(ex.map(read_one, logins))
        if fmt == "portal":
            extra = {x for x in os.environ.get("MITTI_EXTRA_SET_CLEANERS", "Pema Dolkar").split(",")}
            o.USE_JSON = True
            o.out(portalplan.build(reads_, extra))
            return
        reps = [dryrun.simulate(r["read"]) if r.get("read") else {"account": r["name"], "error": r["error"]} for r in reads_]
        o.out(reps if all_accounts else reps[0], lambda d: "\n\n".join((f"=== {r['account']} — could not read: {r['error']}" if r.get("error") else dryrun.render(r)) for r in (d if isinstance(d, list) else [d])))
    _run(go)


# ── status / profile ──────────────────────────────────────────────────────
@cli.command()
def status():
    """One-screen overview of the account: profile, training x/y, overdue, heads-ups, counts."""
    def go():
        c = _client()
        t = time.time()
        courses = training.assigned_courses(c)
        data = {"account": c.login.public(), "profile": {k: v for k, v in reads.profile(c).items() if k in ("name", "email", "organisation", "permissionSets", "groups")}, "training": training.summary(courses), "overdue": [x["title"] for x in courses if x["state"] in ("overdue", "expired")], "headsUps": len(reads.heads_up(c)), "counts": reads.counts(c), "seconds": round(time.time() - t, 2)}
        o.out(data, lambda d: (f"{d['profile'].get('name')} <{d['account']['email']}> · {d['profile'].get('organisation')}\n"
                               f"Role: {', '.join(p['name'] for p in d['profile'].get('permissionSets') or [])} · Groups: {', '.join(d['profile'].get('groups') or [])}\n"
                               f"Training: {d['training']['done']}/{d['training']['total']} done · {d['training']['overdue']} overdue · {d['training']['certificates']} certificates\n"
                               f"Overdue: {', '.join(d['overdue']) or 'none'}\nHeads Up: {d['headsUps']} · Actions in org: {d['counts'].get('actionsInOrg')} · Inspections: {d['counts'].get('inspections')} · Schedules: {d['counts'].get('schedules')}\n({d['seconds']}s)"))
    _run(go)


@cli.command()
@click.option("--permissions", is_flag=True, help="Also list every permission flag.")
def profile(permissions):
    """Profile: name, email, organisation, role/permission set, groups, training role."""
    def go():
        c = _client()
        data = reads.profile(c)
        if permissions:
            data["permissions"] = reads.permissions(c)
        o.out(data, lambda d: "\n".join(f"{k}: {v}" for k, v in d.items()))
    _run(go)


@cli.command()
def devices():
    """Devices signed in to this account and the device allowance."""
    _run(lambda: o.out(reads.devices(_client())))


# ── training ──────────────────────────────────────────────────────────────
@cli.command()
@click.option("--state", type=click.Choice(["done", "overdue", "in-progress", "not-started", "expired", "owed"]), help="Filter by state (owed = anything not done).")
def courses(state):
    """Assigned courses with progress, due date, completion and expiry."""
    def go():
        cs = training.assigned_courses(_client())
        if state:
            cs = [x for x in cs if (x["state"] != "done" if state == "owed" else x["state"] == state)]
        o.out(cs, lambda d: o.table(["state", "%", "due", "completed", "expires", "cert", "course"], [[x["state"], x["percent"], (x["dueAt"] or "")[:10], (x["completedAt"] or "")[:10], (x["expiresAt"] or "")[:10], "yes" if x["certificate"] else "", x["title"]] for x in d]))
    _run(go)


@cli.command()
@click.argument("query")
def course(query):
    """One course: lessons, rules, this account's progress."""
    def go():
        c = _client()
        cs = training.assigned_courses(c)
        try:
            mine = training.find_course(cs, query)
            cid = mine["courseId"]
        except LookupError:
            lib = ind.library_index(c)
            hits = [v for v in lib.values() if query.lower() in (v.get("title") or "").lower() or v.get("id") == query]
            if len(hits) != 1:
                raise LookupError(f'"{query}" matches {len(hits)} courses')
            mine, cid = None, hits[0]["id"]
        d = training.course_detail(c, cid)
        d["progress"] = mine
        o.out(d, lambda d: f"{d['title']} ({d['courseId']})\n{d.get('description') or ''}\nLessons:\n" + "\n".join(f"  {i}. {l['title']} [{l['type']}]" for i, l in enumerate(d["lessons"], 1)) + (f"\nProgress: {mine['state']} {mine['percent']}% · completed {mine.get('completedAt') or '-'} · expires {mine.get('expiresAt') or '-'}" if mine else "\nNot assigned to this account."))
    _run(go)


@cli.command()
@click.option("--search", help="Filter by title.")
def library(search):
    """The organisation's course library (every course this account can see, with due/recurring rules)."""
    def go():
        lib = list(ind.library_index(_client()).values())
        if search:
            lib = [x for x in lib if search.lower() in (x.get("title") or "").lower()]
        o.out(lib, lambda d: o.table(["mandatory", "recurring", "due rule", "lessons", "title"], [["yes" if x.get("isMandatory") else "", "yes" if x.get("isRecurring") else "", (f"{(x.get('dueBy') or {}).get('days')}d after assign" if (x.get("dueBy") or {}).get("type") == "relative" else (x.get("dueBy") or {}).get("type") or ""), x.get("lessonsCount"), x.get("title")] for x in d]) + f"\n{len(d)} courses")
    _run(go)


@cli.command()
@click.argument("query")
def search(query):
    """Search the training catalogue (courses, playlists) as the learner sees it."""
    def go():
        res = _client().hippo("search/catalog") or []
        hits = [{"id": x.get("id"), "type": x.get("type"), "title": x.get("title")} for x in res if query.lower() in (x.get("title") or "").lower()]
        o.out(hits, lambda d: o.table(["type", "id", "title"], [[x["type"], x["id"], x["title"]] for x in d]))
    _run(go)


@cli.group()
def certificates():
    """Course completion certificates: list and download PDFs."""


@certificates.command("list")
def certificates_list():
    """Certificates this account has earned."""
    _run(lambda: o.out(training.certificates(_client()), lambda d: o.table(["completed", "course", "certificate id"], [[(x["completedAt"] or "")[:10], x["title"], x["certificateId"]] for x in d])))


@certificates.command("download")
@click.argument("query", default="all")
@click.option("--out", "out_dir", default=".", type=click.Path(file_okay=False), help="Folder to save PDFs into.")
def certificates_download(query, out_dir):
    """Download certificate PDF(s): a course name/id or 'all'."""
    def go():
        c = _client()
        certs = training.certificates(c)
        if query != "all":
            certs = [x for x in certs if query.lower() in (x["title"] or "").lower() or query in (x["courseId"], x["certificateId"])]
            if not certs:
                raise LookupError(f'No certificate matches "{query}"')
        os.makedirs(out_dir, exist_ok=True)
        saved = []
        for x in certs:
            path = os.path.join(out_dir, f"{training.slug(c.login.name)}-{training.slug(x['title'])}.pdf")
            n = c.download(training.certificate_url(c, x["certificateId"]), path)
            saved.append({"course": x["title"], "file": os.path.abspath(path), "bytes": n})
        o.out(saved, lambda d: "\n".join(f"saved {x['file']} ({x['bytes']} bytes)" for x in d))
    _run(go)


@cli.command("training-home")
def training_home():
    """Everything else on the Training home screen: plan, features, playlists, rapid refresh, stars, achievements…"""
    _run(lambda: o.out(training.extras(_client())))


# ── inductions (types, who, flow) ─────────────────────────────────────────
@cli.group()
def inductions():
    """Induction types: client, due/expiry rules, who has each, done vs owed, and the completion flow."""


def _types(refresh_scan: bool, source: str) -> list[dict]:
    c = _client()
    lib = ind.library_index(c)
    if source == "scan":
        data = ind.cached() if not refresh_scan else None
        data = data or ind.scan(_logins())
    else:
        data = ind.from_portal()
    rows = ind.types(data, lib)
    # add every type Abhi's account knows about (assigned + earlier catalogue) even if no cleaner has it
    known = {r["title"].strip().lower() for r in rows}
    extra = [{"courseId": x["courseId"], "title": x["title"]} for x in training.assigned_courses(c)] + [{"courseId": x["courseId"], "title": x["title"]} for x in flows._snapshot().get("inductions", [])]
    for x in extra:
        if x["title"].strip().lower() in known:
            continue
        known.add(x["title"].strip().lower())
        rows += ind.types({"accounts": [{"ok": True, "name": "-", "email": "-", "courses": [{"courseId": x["courseId"], "title": x["title"], "state": "n/a"}]}]}, lib)
        rows[-1].update({"assigned": 0, "done": 0, "owed": 0, "overdue": 0, "expired": 0, "cleaners": []})
    return rows


@inductions.command("list")
@click.option("--source", type=click.Choice(["portal", "scan"]), default="portal", help="Per-cleaner data: the portal's scheduled audit (default) or a live scan of every login.")
@click.option("--refresh", is_flag=True, help="With --source scan: log in to every account again instead of using the cache.")
def inductions_list(source, refresh):
    """Every induction type: client, due rule, expiry rule, assigned / done / owed / overdue."""
    _run(lambda: o.out(_types(refresh, source), lambda d: o.table(["assigned", "done", "owed", "overdue", "due rule", "expiry", "client", "induction"], [[r["assigned"], r["done"], r["owed"], r["overdue"], r["dueRule"], r["expiryRule"], r["client"], r["title"]] for r in d]) + f"\n{len(d)} induction types"))


@inductions.command("who")
@click.argument("type_query", metavar="TYPE")
@click.option("--owed", is_flag=True, help="Only cleaners who still owe it.")
@click.option("--done", "only_done", is_flag=True, help="Only cleaners who have completed it.")
@click.option("--source", type=click.Choice(["portal", "scan"]), default="portal")
def inductions_who(type_query, owed, only_done, source):
    """Which cleaners have an induction type, and who's done vs who owes it."""
    def go():
        t = ind.find_type(_types(False, source), type_query)
        cl = [x for x in t["cleaners"] if (not owed or x["state"] != "done") and (not only_done or x["state"] == "done")]
        d = {**{k: v for k, v in t.items() if k != "cleaners"}, "cleaners": cl}
        o.out(d, lambda d: f"{d['title']} · {d['client']}\nDue: {d['dueRule']} · Expiry: {d['expiryRule']} · Mandatory: {'yes' if d['mandatory'] else 'no'}\n{d['done']}/{d['assigned']} done · {d['owed']} owed · {d['overdue']} overdue\n" + o.table(["state", "%", "due", "completed", "expires", "cleaner"], [[x["state"], x.get("percent"), (x.get("dueAt") or "")[:10], (x.get("completedAt") or "")[:10], (x.get("expiresAt") or "")[:10], x["name"]] for x in d["cleaners"]]))
    _run(go)


@inductions.command("flow")
@click.argument("type_query", metavar="TYPE", default="")
@click.option("--all", "all_types", is_flag=True, help="Every induction type.")
@click.option("--markdown", is_flag=True, help="Markdown (for docs/induction-flows.md).")
@click.option("--record", is_flag=True, help="Save a full flow read via --as <cleaner who has it assigned> into the package data, so later runs as Abhi show it.")
def inductions_flow(type_query, all_types, markdown, record):
    """Documented completion steps for an induction (from read-only metadata; nothing is started)."""
    def go():
        c = _client()
        lib = ind.library_index(c)
        assigned = {x["courseId"]: x["title"] for x in training.assigned_courses(c)}
        types_ = dict(assigned)
        for x in flows._snapshot().get("inductions", []):
            types_.setdefault(x["courseId"], x["title"])
        if all_types:
            targets = list(types_.items())
        else:
            if not type_query:
                raise LookupError("Give an induction type or --all")
            q = type_query.lower()
            hits = [(k, v) for k, v in types_.items() if k == type_query or q in v.lower() or training.slug(type_query) in training.slug(v)]
            if not hits:
                hits = [(k, v.get("title")) for k, v in lib.items() if q in (v.get("title") or "").lower()]
            if len(hits) != 1:
                raise LookupError(f'"{type_query}" matches {len(hits)} types' + (": " + "; ".join(h[1] for h in hits[:10]) if hits else ""))
            targets = hits
        fl = [flows.course_flow(c, cid, title, lib) for cid, title in targets]
        if record:
            for f in fl:
                if f["coverage"].startswith("full (every lesson's slides from live metadata)"):
                    flows.record_observed(f)
        if markdown:
            print("\n".join(flows.flow_markdown(f) for f in fl))
            return
        o.out(fl if all_types else fl[0], lambda d: "\n".join(flows.flow_markdown(f) for f in (d if isinstance(d, list) else [d])))
    _run(go)


@cli.command()
@click.option("--source", type=click.Choice(["portal", "scan"]), default="scan", help="scan = log in to every account now (fast HTTP); portal = last scheduled audit.")
@click.option("--cached", is_flag=True, help="Use the last scan instead of logging in again.")
def overdue(source, cached):
    """Overdue / expired courses across all accounts."""
    def go():
        data = ind.from_portal() if source == "portal" else ((ind.cached() if cached else None) or ind.scan(_logins()))
        rows = ind.overdue(data)
        o.out({"source": data.get("source", "live scan"), "at": data.get("scannedAt"), "seconds": data.get("seconds"), "overdue": rows, "failedLogins": [a["name"] for a in data.get("accounts", []) if not a.get("ok")]},
              lambda d: o.table(["cleaner", "state", "due", "course"], [[r["name"], r["state"], (r.get("dueAt") or "")[:10], r["course"]] for r in d["overdue"]]) + f"\n{len(d['overdue'])} overdue · failed logins: {', '.join(d['failedLogins']) or 'none'}" + (f" · {d['seconds']}s" if d.get("seconds") else ""))
    _run(go)


# ── accounts ──────────────────────────────────────────────────────────────
@cli.group()
def accounts():
    """The Mitti logins on file: list, check, status for all, export."""


@accounts.command("list")
def accounts_list():
    """Logins on file (names and emails only)."""
    _run(lambda: o.out([l.public() for l in _logins()], lambda d: o.table(["name", "email"], [[x["name"], x["email"]] for x in d]) + f"\n{len(d)} logins"))


@accounts.command("check")
@click.option("--workers", default=8, show_default=True)
def accounts_check(workers):
    """Try every login (plain HTTP, parallel) and report which work."""
    def go():
        from concurrent.futures import ThreadPoolExecutor
        t = time.time()

        def one(l):
            c = MittiClient(l, use_cache=False)
            s = time.time()
            try:
                c.authenticate(force=True)
                return {"name": l.name, "email": l.email, "ok": True, "seconds": round(time.time() - s, 2)}
            except ApiAccessError as e:
                return {"name": l.name, "email": l.email, "ok": True, "apiUnavailable": True, "error": str(e).split(": ", 1)[-1], "seconds": round(time.time() - s, 2)}
            except AuthError as e:
                if is_api_unavailable(getattr(e, "status", None), str(e)):
                    return {"name": l.name, "email": l.email, "ok": True, "apiUnavailable": True, "error": str(e).split(": ", 1)[-1], "seconds": round(time.time() - s, 2)}
                return {"name": l.name, "email": l.email, "ok": False, "error": str(e).split(": ", 1)[-1], "seconds": round(time.time() - s, 2)}
        with ThreadPoolExecutor(workers) as ex:
            rows = list(ex.map(one, _logins()))
        d = {"seconds": round(time.time() - t, 2), "ok": sum(r["ok"] for r in rows), "failed": [r["name"] for r in rows if not r["ok"]], "accounts": rows}
        o.out(d, lambda d: o.table(["ok", "secs", "name", "email", "error"], [["yes" if r["ok"] else "NO", r["seconds"], r["name"], r["email"], r.get("error", "")] for r in d["accounts"]]) + f"\n{d['ok']}/{len(rows)} logins work · {d['seconds']}s")
    _run(go)


@accounts.command("status")
@click.option("--workers", default=8, show_default=True)
def accounts_status(workers):
    """Training x/y for every account (live, parallel plain HTTP)."""
    def go():
        data = ind.scan(_logins(), workers=workers)
        o.out({"seconds": data["seconds"], "accounts": [{k: v for k, v in a.items() if k != "courses"} for a in data["accounts"]]},
              lambda d: o.table(["ok", "done", "total", "overdue", "certs", "secs", "name"], [["yes" if a["ok"] else "NO", (a.get("summary") or {}).get("done", ""), (a.get("summary") or {}).get("total", ""), (a.get("summary") or {}).get("overdue", ""), (a.get("summary") or {}).get("certificates", ""), a["seconds"], a["name"]] for a in d["accounts"]]) + f"\n{len(d['accounts'])} accounts in {d['seconds']}s")
    _run(go)


@accounts.command("export")
@click.argument("path", type=click.Path(dir_okay=False))
@click.option("--include-passwords", is_flag=True, help="Add a password column (the file is written 0600; never printed).")
@click.option("--check", "do_check", is_flag=True, help="Add a 'login works' column (logs in to each account).")
def accounts_export(path, include_passwords, do_check):
    """Export the logins to an .xlsx spreadsheet."""
    def go():
        from openpyxl import Workbook
        ls = _logins()
        works = {}
        if do_check:
            for l in ls:
                try:
                    MittiClient(l, use_cache=False).authenticate(force=True)
                    works[l.email] = "yes"
                except AuthError:
                    works[l.email] = "no"
        wb = Workbook()
        ws = wb.active
        ws.title = "Mitti logins"
        head = ["Name", "Email"] + (["Password"] if include_passwords else []) + (["Login works"] if do_check else [])
        ws.append(head)
        for l in ls:
            ws.append([l.name, l.email] + ([l.password] if include_passwords else []) + ([works.get(l.email)] if do_check else []))
        for col, width in zip("ABCD", (30, 36, 22, 12)):
            ws.column_dimensions[col].width = width
        wb.save(path)
        os.chmod(path, 0o600)
        o.out({"file": os.path.abspath(path), "rows": len(ls), "passwords": include_passwords, "checked": do_check}, lambda d: f"Wrote {d['rows']} logins to {d['file']}" + (" (with passwords, mode 0600)" if include_passwords else ""))
    _run(go)


# ── other app areas ───────────────────────────────────────────────────────
@cli.command()
@click.option("--limit", default=30, show_default=True)
def notifications(limit):
    """In-app notifications (read only — never marks them seen)."""
    _run(lambda: o.out(reads.notifications(_client(), limit), lambda d: o.table(["at", "seen", "type", "text"], [[(x["at"] or "")[:16], "yes" if x["seen"] else "", x.get("workflow"), x["text"]] for x in d])))


@cli.command("heads-up")
def heads_up():
    """Heads Up announcements sent to this account and whether they're acknowledged."""
    _run(lambda: o.out(reads.heads_up(_client()), lambda d: o.table(["published", "ack", "from", "title"], [[(x["publishedAt"] or "")[:10], "yes" if x["acknowledged"] else "NO", x.get("author"), x["title"]] for x in d])))


@cli.command()
def documents():
    """Document library + this user's own uploaded documents (types: Employee ID, SC Lite…)."""
    _run(lambda: o.out(reads.documents(_client())))


@cli.command()
def companies():
    """Contractor companies linked to this user."""
    _run(lambda: o.out(reads.companies(_client())))


@cli.command()
def attendance():
    """Sign-on (site attendance) history."""
    _run(lambda: o.out(reads.attendance(_client())))


@cli.group()
def org():
    """Organisation-wide directory this account can see: groups, sites, users."""


@org.command("info")
def org_info():
    """Organisation name, counts and this account's permission flags."""
    def go():
        c = _client()
        p = reads.profile(c)
        o.out({"organisation": p.get("organisation"), "organisationId": p.get("organisationId"), "counts": reads.counts(c), "groups": len(reads.org_groups(c)), "sites": len(reads.org_sites(c)), "permissions": reads.permissions(c)})
    _run(go)


@org.command("groups")
def org_groups():
    """Groups in the organisation."""
    _run(lambda: o.out(reads.org_groups(_client()), lambda d: "\n".join(x["name"] for x in d) + f"\n{len(d)} groups"))


@org.command("sites")
@click.option("--search", help="Filter by name.")
def org_sites(search):
    """Sites (clients / locations) in the organisation."""
    def go():
        s = reads.org_sites(_client())
        if search:
            s = [x for x in s if search.lower() in (x["name"] or "").lower()]
        o.out(s, lambda d: o.table(["label", "name"], [[x.get("label"), x["name"]] for x in d]) + f"\n{len(d)} sites")
    _run(go)


@org.command("users")
@click.option("--search", help="Name or email contains.")
@click.option("--limit", default=50, show_default=True)
def org_users(search, limit):
    """Users in the organisation directory."""
    _run(lambda: o.out(reads.org_users(_client(), search, limit), lambda d: o.table(["active", "last seen", "name", "email"], [["yes" if x["active"] else "", (x.get("lastSeenAt") or "")[:10], x["name"], x["email"]] for x in d])))


@cli.command()
@click.option("--mine", is_flag=True, help="Only actions assigned to / created by this account.")
@click.option("--limit", default=50, show_default=True)
def actions(mine, limit):
    """Actions (tasks) visible to this account."""
    _run(lambda: o.out(reads.actions(_client(), mine, limit), lambda d: o.table(["status", "priority", "due", "title"], [[x["status"], x["priority"], (x.get("dueAt") or "")[:10], x["title"]] for x in d])))


@cli.command()
def templates():
    """Inspection templates visible to this account."""
    _run(lambda: o.out(reads.templates(_client()), lambda d: o.table(["archived", "owner", "name"], [["yes" if x["archived"] else "", x["owner"], x["name"]] for x in d])))


@cli.command()
def inspections():
    """Inspections this account can see."""
    _run(lambda: o.out(reads.inspections(_client())))


@cli.command()
def schedules():
    """Inspection schedules assigned to this account."""
    _run(lambda: o.out(reads.schedules(_client())))


@cli.command()
def analytics():
    """Analytics reports (dashboards) this account can open."""
    _run(lambda: o.out(reads.analytics_reports(_client()), lambda d: o.table(["created", "owner", "report"], [[(x["createdAt"] or "")[:10], x.get("owner"), x["name"]] for x in d])))


# ── generic read-only escape hatches ──────────────────────────────────────
@cli.command("get")
@click.argument("path")
@click.option("--api", type=click.Choice(["hippo", "public", "app"]), default="hippo", show_default=True)
def get_cmd(path, api):
    """GET any read endpoint (e.g. `get user-progress/current`, `get /feed/groups --api public`)."""
    def go():
        c = _client()
        fn = {"hippo": c.hippo, "public": c.public, "app": c.app}[api]
        o.out(fn(path if api == "hippo" else ("/" + path.lstrip("/"))))
    _run(go)


@cli.command("rpc")
@click.argument("method")
@click.option("--field", "fields", multiple=True, metavar="N=VALUE", help="Request field (repeatable). Integers are sent as varints.")
@click.option("--me", "me_field", type=int, help="Put this account's user UUID in field N.")
def rpc_cmd(method, fields, me_field):
    """Call a read-only s12 gRPC-web method (Get*/List*/Search*/Count*…), decoded schema-less."""
    def go():
        c = _client()
        f = []
        if me_field:
            f.append((me_field, c.user_uuid()))
        for kv in fields:
            k, v = kv.split("=", 1)
            f.append((int(k), int(v) if v.lstrip("-").isdigit() else v))
        m = method if method.startswith("s12.") else "s12." + method
        o.out(c.rpc(m, f))
    _run(go)


@cli.command()
def endpoints():
    """Print where the endpoint map lives (docs/mitti-api.md) and the read-only rules."""
    here = os.path.dirname(os.path.abspath(__file__))
    doc = os.path.normpath(os.path.join(here, "..", "..", "..", "docs", "mitti-api.md"))
    o.out({"doc": doc, "rules": "GET reads + read-named gRPC methods only; training progress/answer endpoints are blocked; the only write is reset-password."}, lambda d: f"Endpoint map: {d['doc']}\n{d['rules']}")


# ── the one write ─────────────────────────────────────────────────────────
@cli.command("reset-password")
@click.argument("who")
@click.option("--dry-run", is_flag=True, help="Show the request without sending it.")
@click.option("--yes", is_flag=True, help="Really send the password-reset email.")
def reset_password(who, dry_run, yes):
    """Ask Mitti to email a password-reset link to a cleaner's login (needs --yes or --dry-run)."""
    def go():
        if not dry_run and not yes:
            raise LookupError("This emails the cleaner a real reset link. Add --yes to send, or --dry-run to preview.")
        try:
            email = lg.pick(_logins(), who).email
        except lg.LoginError:
            if "@" not in who:
                raise
            email = who
        r = request_password_reset(email, dry_run=dry_run)
        r["email"] = email
        o.out(r, lambda d: ("DRY RUN (nothing sent): " if d.get("dryRun") else ("SENT: " if d["ok"] else "NOT SENT: ")) + f"Mitti password reset for {d['email']}" + (f" — {d.get('message')}" if d.get("message") else ""))
    _run(go)


# ── REPL (CLI-Anything ReplSkin) ──────────────────────────────────────────
def _repl():
    from cli_anything.mitti.utils.repl_skin import ReplSkin
    skin = ReplSkin("mitti", version=__version__)
    skin.print_banner()
    session = skin.create_prompt_session()
    while True:
        try:
            line = skin.get_input(session, project_name=STATE["as"] or "abhi").strip()
        except (KeyboardInterrupt, EOFError):
            skin.print_goodbye()
            break
        if not line:
            continue
        if line in ("quit", "exit", "q"):
            skin.print_goodbye()
            break
        if line in ("help", "?"):
            skin.help({name: (cmd.help or "").split("\n")[0] for name, cmd in sorted(cli.commands.items())})
            continue
        if line.startswith("as "):
            STATE["as"] = line[3:].strip() or None
            skin.success(f"Now using {STATE['as'] or 'Abhi'}")
            continue
        try:
            cli.main(args=shlex.split(line), standalone_mode=False)
        except SystemExit:
            pass
        except click.UsageError as e:
            skin.error(str(e))
        except Exception as e:  # noqa: BLE001
            from cli_anything.mitti.core.redact import scrub_text
            skin.error(scrub_text(str(e)))


if __name__ == "__main__":
    main()
