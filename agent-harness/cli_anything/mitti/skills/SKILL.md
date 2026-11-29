---
name: cli-anything-mitti
description: Read-only CLI for Mitti (SafetyCulture) training/compliance as the CBR cleaners' logins — status, courses, certificates, induction types and who owes them, induction step-by-step docs, org directory, notifications, and password-reset emails.
---

# cli-anything-mitti

Binary: `mitti` (alias `cli-anything-mitti`). Add `--json` before the command for machine output.
Default account is Abhi; `--as <name|email>` picks another login from the `mitti-logins` secret.

## Commands
| Command | What it does |
|---|---|
| `status` | Profile, role, groups, training x/y done, overdue list, heads-ups, org counts |
| `profile [--permissions]` | Name, email, org, permission set, groups, documents, companies |
| `devices` | Signed-in devices and allowance |
| `courses [--state done/overdue/in-progress/not-started/expired/owed]` | Assigned courses with %, due, completed, expiry, certificate |
| `course <query>` | One course: rules, lessons, this account's progress |
| `library [--search]` | All 399 courses in the org library with mandatory/recurring/due rules |
| `search <q>` | Training catalogue search |
| `certificates list` / `certificates download [query/all] --out DIR` | Certificates; download PDFs |
| `training-home` | Plan, stars, leaderboard, playlists, refreshers, banners, up-next |
| `inductions list [--source portal/scan]` | Every induction type: client, due rule, expiry rule, assigned/done/owed/overdue |
| `inductions who <type> [--owed/--done]` | Which cleaners have it and their state |
| `inductions flow <type> / --all [--markdown]` | Documented completion steps (slides, controls, quiz counts, acknowledgement, certificate) — metadata only |
| `overdue [--source scan/portal] [--cached]` | Overdue/expired courses across all accounts |
| `accounts list/check/status/export FILE.xlsx` | Logins on file, which work, per-account training, xlsx (passwords only with `--include-passwords`) |
| `notifications [--limit]`, `heads-up`, `documents`, `companies`, `attendance` | Inbox-style reads (never marks anything seen) |
| `org info/groups/sites/users`, `actions [--mine]`, `templates`, `inspections`, `schedules`, `analytics` | Org-wide reads |
| `get <path> [--api hippo/public/app]`, `rpc <s12 method> [--field N=V] [--me N]` | Raw read escape hatches (guarded) |
| `endpoints` | Where the endpoint map lives |
| `run [--all] [--course TYPE]` | **Simulation only.** Logs in (GET-only, strict guard), checks every assigned course (done / not started / part-way from lesson-progress + current attempt), and prints an offline walkthrough of the remaining slides: `would: <action> — button '<label>'`, quiz question + options + `would: select an answer → submit → feedback → 'Continue'` (no answer chosen), `would: Exit Lesson`, and a summary (lessons/slides/quizzes/minutes). Zero writes; no live mode exists. |
| `reset-password <who> --dry-run/--yes` | Ask Mitti to email a reset link (only write; never test on a real cleaner) |

## Rules for agents
- Never start, answer, or complete training or mark progress — the CLI cannot, and must not be extended to.
- Never print or log passwords or tokens; the CLI scrubs output, don't bypass it.
- `reset-password --yes` emails a real person: only when the user asked for that cleaner.
