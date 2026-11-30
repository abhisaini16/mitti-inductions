# MITTI.md — SOP for the cli-anything-mitti harness

Built with the **CLI-Anything** methodology (https://github.com/HKUDS/CLI-Anything, `cli-anything-plugin/HARNESS.md`).
This is the `<SOFTWARE>.md` standard-operating-procedure doc that HARNESS.md asks for.

## Phase 1 — analysis (what Mitti is)
- Mitti = white-labelled SafetyCulture (iAuditor) + SafetyCulture Training (EdApp, "hippo"). Web app at app.mitti.com,
  served for this org from app.au.safetyculture.com.
- Backends: a public REST API (api.safetyculture.io), app REST (`/api/v2`), hippo training REST
  (`/api/v3/training/hippo/api`), s12 gRPC-web services (`/api/v3/s12.*`), Knock for in-app notifications.
- One bearer token from the password grant (`POST /auth`) works on all of them — no browser needed.
- Mapping was done from Abhi's learner login only (crawl of 60 pages / 4,156 requests with a read-only request
  guard, plus the training bundle's route table). Full map: `../docs/mitti-api.md`.

## Phase 2 — architecture
| CLI-Anything element | Here |
|---|---|
| package `cli-anything-<software>` | `cli-anything-mitti` (setup.py, `find_namespace_packages(include=["cli_anything.*"])`) |
| `cli_anything/` namespace package (no `__init__.py`) | `cli_anything/mitti/` |
| `<software>_cli.py` with Click groups | `mitti_cli.py`: groups `certificates`, `inductions`, `accounts`, `org`; flat read commands |
| `core/` backend wrappers | `client.py` (auth, token cache, retries), `guard.py` (read-only), `protowire.py` (gRPC-web), `training.py`, `reads.py`, `inductions.py`, `flows.py`, `logins.py`, `redact.py` |
| `utils/repl_skin.py` (copied verbatim) | REPL is the default when no command is given; `as <who>` switches account in the REPL |
| root `--json` | every command; output always passes through `redact.scrub` |
| `skills/SKILL.md` | agent-facing usage guide, shipped as package data |
| `tests/TEST.md`, `test_core.py`, `test_full_e2e.py` | offline unit tests + opt-in live E2E (`MITTI_E2E=1`) |
| entry point `cli-anything-mitti` | plus the short alias `mitti` (symlinked into `~/.local/bin`) |

## Phase 3 — rules the implementation enforces
1. **Read-only.** `core/guard.py` refuses every non-GET request except: `POST /auth` (login), `POST /users/search`
   (a read), read-named gRPC methods (`Get|List|Search|Count|Check…`, minus token/subscribe/track methods), and
   `POST https://app.mitti.com/api/v2/passwordreset` (the one write: asks Mitti to email a reset link; needs `--yes`).
2. **No training progress, ever.** Interactions, lesson/slide progress, attempts, games, stars, Brain Boost, social and
   assessment posts are documented in `docs/mitti-api.md` §4 and refused by the guard. There is no start/answer/
   complete command, and `inductions flow` is documentation built from metadata only; quiz slides show a question
   count, never answers.
3. **No secrets in output.** Passwords are loaded from the `mitti-logins` secret (or `--logins` / `MITTI_LOGINS_FILE`)
   and registered with `redact.remember`; every output and error is scrubbed (passwords, tokens, JWTs, signed URLs).
   Tokens are cached per account in `~/.config/cli-anything-mitti/sessions/` (0600), never printed.
4. **Fast.** Plain HTTP, token reuse, 401 → one re-login, 429 → backoff; cross-account commands run 8 in parallel.

## Phase 4 — operating it
```
mitti                         # REPL as Abhi
mitti status                  # one-screen summary
mitti --as "Shikha" courses   # another login (cross-account reads were already built; prefer portal data)
mitti inductions list         # every induction type: client, due/expiry rule, done vs owed (portal audit data)
mitti inductions who "JLL INDUCTION" --owed
mitti inductions flow --all --markdown > ../docs/induction-flows.md
mitti accounts check          # which logins work (~10 s for 30)
mitti reset-password Shikha --dry-run   # preview; --yes really emails the cleaner
mitti --as "Shikha Saini" run           # SIMULATION: what's left and how it would be clicked through (no writes)
mitti run --all --course battery        # same, every login, one course type
```
Logins: `gcloud secrets versions access latest --secret=mitti-logins --project=cbr-automation-510513` is read
automatically when gcloud is on PATH.

## Phase 5 — limits found (learner role)
Training admin (`/training/manage`) denied; `/feed/issues` and `/feed/assets` 403; slide metadata 403 for courses not
assigned to the caller (23 of 33 induction types → structure-only flow docs; BATTERY-OPERATED EQUIPMENT and Bendigo Bank were read via `--as` a cleaner who has them assigned and recorded with `inductions flow … --record`); inspections/schedules/attendance empty.

## `mitti run` — simulation only
- Read phase (`core/runplan.py`) runs inside `guard.strict_read_only()`: only GET/HEAD, the login POST and read RPCs
  pass; even the password-reset POST is refused. Reads: course-collections/sync, courseprogress/sync,
  course/{id}/lessons, lessons/sync, `GET lesson-progress?lessonIds[n]=` (per-lesson opened/completed) and
  `GET lesson-progress/attempts?lessonIds[n]=` (slide ids of the unfinished attempt → resume position).
- Walkthrough (`core/dryrun.py`) has no HTTP client and imports nothing that can reach the network; it works only on
  the read-phase data, never chooses or reveals an answer, and there is no flag that makes it live.
- `tests/test_core.py::test_mitti_run_makes_no_writes` drives `mitti run` through a recording fake session and asserts
  the only non-GET request is the login POST.

## Portal run plan (`mitti run --all --format portal`)
- `core/portalplan.py` turns the read-phase data into the Master Portal's `mitti-plan` snapshot: per cleaner, each
  course's state (done / part-way / overdue / not-started), due date, resume point (lesson X of Y + slide), slides and
  quiz slides left, estimated minutes, plus a shared step list per incomplete course. Quiz steps carry question,
  options (A–Z, no correctness) and selection type only.
- `--only "Name,Name"` limits the accounts; `--space N` reads them one at a time, N seconds apart.
- Pema Dolkar's extra Dimeo set (courses in a collection, or held by no other account in the run) is flagged
  `extra` and left out of the "left" totals. Override the list of such cleaners with `MITTI_EXTRA_SET_CLEANERS`.
- A course flow that was fully mapped once is reused for the other accounts in the same run (progress stays per account).
- The scheduled `mitti-audit` job runs this after its audit push (`scripts/lib/runplan.js`), only for logins that
  worked in the audit, spaced 3 s apart (`MITTI_RUNPLAN_SPACE`), and PUTs the result to
  `/api/compliance/snapshot/mitti-plan` with the same push token. `MITTI_RUNPLAN=0` turns it off. A failure is logged,
  never a job failure, and the token is redacted from any error text.
