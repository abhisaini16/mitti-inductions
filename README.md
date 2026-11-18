# Mitti induction CLI

Read-only command line for the Mitti induction portal (`https://mitti.com.au`, which redirects to Mitti by SafetyCulture). It logs in as a cleaner, lists the inductions assigned to that account, and can print the structure of each one.

Phase 1 maps the courses and stops before any quiz answer, progress update, upload, or completion. Nothing on the account is submitted.

The command shape follows [CLI-Anything](https://github.com/HKUDS/CLI-Anything): one command group, `--json` for agents, and a backend that drives the real product. CLI-Anything's generator emits a Python Click harness. This repo is Node 20 because it is meant to run as a Google Cloud Run Job, the same way the other CBR Facilities automations run.

## What it talks to

Login starts at `https://app.mitti.com/` and goes through Auth0 at `auth.safetyculture.com`. The session then lands on `https://app.au.safetyculture.com`.

Playwright only performs that login. After the session exists, the CLI reads Mitti's training API in the browser:

- `GET /api/v3/training/hippo/api/course-collections/sync` for assigned courses
- `GET /api/v3/training/hippo/api/courseprogress/sync` for status, score, and certificates
- `GET /api/v3/training/hippo/api/lessons/sync?ids=<one lesson>` for slide types

The public `api.mitti.com` token API is not used. Creating a token would change the account, and this cleaner login does not have one. The native Inductions player (`InductionsPlayerService/ListInductionProgresses`) returns no assignments for this account. The inductions are the eight training courses below.

A route guard aborts any `POST` to lesson progress, slide progress, or course progress.

## Setup

Node 20 or newer.

```bash
npm install
npx playwright install chromium
```

On a machine that already has Google Chrome you can skip the browser download:

```bash
export MITTI_BROWSER_CHANNEL=chrome
```

## Credentials

The CLI reads credentials from the environment, or from a JSON file. It never writes the password into the repo, logs, or command output.

Environment:

```bash
export MITTI_EMAIL='you@example.com'
export MITTI_PASSWORD='from-your-secret-manager'
```

File (this becomes Secret Manager secret `mitti-logins`):

```bash
export MITTI_LOGINS_FILE=/secrets/mitti-logins
export MITTI_LOGIN=example-cleaner
```

The file is a list of `{name, email, password}`. See `tests/data/mitti-logins.example.json`. That example is fake. Do not replace it with a real password in git.

If both the environment variables and a file are present, the environment variables win. If the file has more than one person, set `MITTI_LOGIN` to the `name`.

## Usage

```bash
node scripts/mitti-cli.js login
node scripts/mitti-cli.js list
node scripts/mitti-cli.js list completed
node scripts/mitti-cli.js show jll-induction
node scripts/mitti-cli.js run jll-induction
node scripts/mitti-cli.js profile
node scripts/mitti-cli.js certificates
node scripts/mitti-cli.js audit --logins tests/data/mitti-logins.example.json
node scripts/mitti-cli.js --json list
```

`audit` reads every `{name, email, password}` in the file. Each person gets a new browser context. It prints that person's inductions and one of `all complete`, `needs N`, or `login failed`, then a final `✅` or `❌` line. `❌` means a login failed or Telegram was configured and the send failed. Someone who still has inductions to finish is `needs N` and the audit itself still exits 0 when every login worked.

If `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` are both set, the same summary is sent to that chat. If either is unset, Telegram is skipped. The bot token is never printed.

Each induction also has its own script:

```bash
node scripts/run-jll-induction.js
```

Cloud Run Job entry point:

```bash
node commands/cloud/run-job.js list
node commands/cloud/run-job.js run jll-induction
node commands/cloud/run-job.js scripts/run-jll-induction.js
```

The last line of a human run is a `✅` or `❌` summary. The process exits 0 on success and 1 on failure. `--json` prints one JSON document with `ok` and `summary` instead of the extra text.

`run` prints the lesson and slide plan and exits successfully without submitting. It is not course completion.

## Induction map

Explored 18 November 2026 as Abhi Abhi, Cleaner at Dimeo Cleaning Services. Groups: Branch - Cleaner (SP), Dimeo DE Onboarding, Dimeo SPE Onboarding. No credentials on file. Home also showed 12 inspections remaining; those are not inductions and this CLI does not open them.

All eight assigned courses are completed. None are in progress. The Training manage library is not available to this role (the page says permission denied). A catalog request from that route reported 384 organisation courses; they are not assigned to this login and there is no command for them.

No course contains a video, document upload, or signature slide. Login from this environment showed no captcha and no 2FA.

| Induction | Client / site | Status for this account | Steps | Step types | CLI command | Blockers |
| --- | --- | --- | --- | --- | --- | --- |
| Dimeo Induction for Service Partners | Dimeo Cleaning Services (service partners) | Completed. Score 49.5. Certificate expires 2027-07-29. Due 2026-10-05, still flagged overdue. | 13 lessons, 96 slides | reading 50, interactive 27, quiz 6, exit 13, certificate | `node scripts/mitti-cli.js run dimeo-induction-for-service-partners` | No captcha, 2FA, upload, or signature. Phase 1 does not submit. Interactive and quiz slides need the player in phase 2. |
| JLL - Modern Slavery Express Training | JLL, assigned by Dimeo Cleaning Services | Completed. Score 100. Certificate, no expiry. Due 2026-06-21, still flagged overdue. | 1 lesson, 4 slides | reading 3, exit 1, certificate | `node scripts/mitti-cli.js run jll-modern-slavery-express-training` | Same. No quiz slides. |
| Code of Conduct 2026 | Dimeo Cleaning Services | Completed. Score 0. Certificate, no expiry. Due 2026-11-13, still flagged overdue. | 1 lesson, 17 slides | reading 6, interactive 10, exit 1, certificate | `node scripts/mitti-cli.js run code-of-conduct-2026` | Same. Certificate was issued with a zero score, so completion is not a high quiz mark. |
| Policies and Procedures 2026 | Dimeo Cleaning Services | Completed. Score 42.9. Certificate, no expiry. Due 2026-11-13, still flagged overdue. | 7 lessons, 60 slides | reading 33, interactive 10, quiz 10, exit 7, certificate | `node scripts/mitti-cli.js run policies-and-procedures-2026` | Same. Includes one survey slide. |
| Safety Induction Modules 2026 | Dimeo Cleaning Services | Completed. Score 75. Certificate, no expiry. Due 2026-11-13, still flagged overdue. | 4 lessons, 43 slides | reading 22, interactive 16, quiz 1, exit 4, certificate | `node scripts/mitti-cli.js run safety-induction-modules-2026` | Same. |
| Staff Attendance System - Cleaner | Dimeo Cleaning Services (internal) | Completed. Score 100. Certificate, no expiry. Due 2025-06-02, still flagged overdue. | 1 lesson, 9 slides | reading 8, exit 1, certificate | `node scripts/mitti-cli.js run staff-attendance-system-cleaner` | Same. No quiz slides. |
| Dental Syringe Disposal | Dimeo Cleaning Services (no site name on the course) | Completed. Score 0. Certificate, no expiry. No due date. | 1 lesson, 6 slides | reading 3, interactive 1, quiz 1, exit 1, certificate | `node scripts/mitti-cli.js run dental-syringe-disposal` | Same. |
| JLL INDUCTION | JLL, assigned by Dimeo Cleaning Services | Completed. Score 100. Certificate, no expiry. No due date. | 1 lesson, 23 slides | reading 22, exit 1, certificate | `node scripts/mitti-cli.js run jll-induction` | Same. Reading and exit only. |

Interactive slides are comparison, categorise, reveal, expandable list, scratch-to-reveal, connect, drag-to-match, chat, and list. Quiz slides are multiple choice, true/false, circle-the-answer, missing word, and survey. Reading slides are titles, text sequences, image galleries, sliders, and scrolling mixes. Every lesson ends with an exit slide. The snapshot used for client names and this table is `tests/data/induction-catalog.json`. `list` and `show` still read the live account.

## Tests

```bash
npm test
```

The tests cover credential loading, slide classification, the read-only plan, Cloud Run argument parsing, and a check that no file contains a real password. They do not log in.

## Cloud Run

The container command is `node commands/cloud/run-job.js`. Pass the induction or command as job args. Deploy notes, including project `cbr-automation-510513` and region `australia-southeast1`, are in `HANDOFF.md`.
