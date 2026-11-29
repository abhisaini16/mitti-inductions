# Mitti induction CLI

Read-only command line for the Mitti induction portal (`https://mitti.com.au`, which redirects to Mitti by SafetyCulture). It logs in as a cleaner, lists the inductions assigned to that account, and can print the structure of each one.

Phase 1 maps the courses and stops before any quiz answer, progress update, upload, or completion. Nothing on the account is submitted.

The command shape follows [CLI-Anything](https://github.com/HKUDS/CLI-Anything): one command group, `--json` for agents, and a backend that drives the real product. CLI-Anything's generator emits a Python Click harness. This repo is Node 20 because it is meant to run as a Google Cloud Run Job, the same way the other CBR Facilities automations run.

## What it talks to

Login starts at `https://app.mitti.com/` and goes through Auth0 at `auth.safetyculture.com`. The session then lands on a regional app host such as `https://app.au.safetyculture.com` or `https://app.au.mitti.com/home`.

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

There are 33 read-only `run` commands. Eight were mapped on the original Cleaner login. The other 25 were read with GET requests from other Dimeo assignments on 18 November 2026. Use of Microfibre is two assignments with the same slide shape: `use-of-microfibre`, and `use-of-microfibre-de` from the Reoccurring Courses (DE) collection. Progress timestamps were checked before and after the reads and did not change.

Target one cleaner with `--logins <file.json> --login-name "<name>"`. The file overrides `MITTI_EMAIL` and `MITTI_PASSWORD` for that command. Do not commit the file.

No mapped course contains a video, document upload, or signature slide. Interactive slides include comparison, categorise, reveal, lists, image maps, and drag-to-match. Quiz slides are multiple choice and similar checks. Every lesson ends on an exit slide.

| Induction | Steps | Step types | CLI command | Blockers |
| --- | --- | --- | --- | --- |
| Dimeo Induction for Service Partners | 13 lessons, 96 slides | reading 50, interactive 27, quiz 6, exit 13 | `node scripts/mitti-cli.js run dimeo-induction-for-service-partners` | Phase 1 does not submit. Quiz slides: 6. No video, upload, or signature. A certificate was already issued on a completed attempt. |
| JLL - Modern Slavery Express Training | 1 lesson, 4 slides | reading 3, exit 1 | `node scripts/mitti-cli.js run jll-modern-slavery-express-training` | Phase 1 does not submit. No quiz slides. No video, upload, or signature. A certificate was already issued on a completed attempt. |
| Code of Conduct 2026 | 1 lesson, 17 slides | reading 6, interactive 10, exit 1 | `node scripts/mitti-cli.js run code-of-conduct-2026` | Phase 1 does not submit. No quiz slides. No video, upload, or signature. A certificate was already issued on a completed attempt. |
| Policies and Procedures 2026 | 7 lessons, 60 slides | reading 33, interactive 10, quiz 10, exit 7 | `node scripts/mitti-cli.js run policies-and-procedures-2026` | Phase 1 does not submit. Quiz slides: 10. No video, upload, or signature. A certificate was already issued on a completed attempt. |
| Safety Induction Modules 2026 | 4 lessons, 43 slides | reading 22, interactive 16, quiz 1, exit 4 | `node scripts/mitti-cli.js run safety-induction-modules-2026` | Phase 1 does not submit. Quiz slides: 1. No video, upload, or signature. A certificate was already issued on a completed attempt. |
| Staff Attendance System - Cleaner | 1 lesson, 9 slides | reading 8, exit 1 | `node scripts/mitti-cli.js run staff-attendance-system-cleaner` | Phase 1 does not submit. No quiz slides. No video, upload, or signature. A certificate was already issued on a completed attempt. |
| Dental Syringe Disposal | 1 lesson, 6 slides | reading 3, interactive 1, quiz 1, exit 1 | `node scripts/mitti-cli.js run dental-syringe-disposal` | Phase 1 does not submit. Quiz slides: 1. No video, upload, or signature. A certificate was already issued on a completed attempt. |
| JLL INDUCTION | 1 lesson, 23 slides | reading 22, exit 1 | `node scripts/mitti-cli.js run jll-induction` | Phase 1 does not submit. No quiz slides. No video, upload, or signature. A certificate was already issued on a completed attempt. |
| BATTERY-OPERATED EQUIPMENT | 1 lesson, 10 slides | reading 7, interactive 2, exit 1 | `node scripts/mitti-cli.js run battery-operated-equipment` | Phase 1 does not submit. No quiz slides. No video, upload, or signature. |
| Bathroom and Shower Cleaning | 3 lessons, 12 slides | reading 4, interactive 5, exit 3 | `node scripts/mitti-cli.js run bathroom-and-shower-cleaning` | Phase 1 does not submit. No quiz slides. No video, upload, or signature. |
| Battery Operated Machines | 1 lesson, 6 slides | reading 2, interactive 3, exit 1 | `node scripts/mitti-cli.js run battery-operated-machines` | Phase 1 does not submit. No quiz slides. No video, upload, or signature. |
| Bendigo Bank - Branch Security and Safety, Arming and Disarming | 1 lesson, 10 slides | reading 3, interactive 3, quiz 3, exit 1 | `node scripts/mitti-cli.js run bendigo-bank-branch-security-and-safety-arming-and-disarming` | Phase 1 does not submit. Quiz slides: 3. No video, upload, or signature. A certificate was already issued on a completed attempt. |
| Carpet Spot Cleaning | 1 lesson, 4 slides | reading 2, interactive 1, exit 1 | `node scripts/mitti-cli.js run carpet-spot-cleaning` | Phase 1 does not submit. No quiz slides. No video, upload, or signature. |
| Chemical and Hazardous Substance Handling | 1 lesson, 8 slides | reading 2, interactive 4, quiz 1, exit 1 | `node scripts/mitti-cli.js run chemical-and-hazardous-substance-handling` | Phase 1 does not submit. Quiz slides: 1. No video, upload, or signature. |
| Cleaning Trolley Set-up | 1 lesson, 6 slides | reading 3, interactive 2, exit 1 | `node scripts/mitti-cli.js run cleaning-trolley-set-up` | Phase 1 does not submit. No quiz slides. No video, upload, or signature. |
| Dusting | 1 lesson, 4 slides | reading 1, interactive 2, exit 1 | `node scripts/mitti-cli.js run dusting` | Phase 1 does not submit. No quiz slides. No video, upload, or signature. |
| Electrical Safety | 3 lessons, 16 slides | reading 8, interactive 5, exit 3 | `node scripts/mitti-cli.js run electrical-safety` | Phase 1 does not submit. No quiz slides. No video, upload, or signature. |
| Elevator and Lift Cleaning | 1 lesson, 6 slides | reading 1, interactive 3, quiz 1, exit 1 | `node scripts/mitti-cli.js run elevator-and-lift-cleaning` | Phase 1 does not submit. Quiz slides: 1. No video, upload, or signature. |
| External areas with Air Blower & Manual equipment | 1 lesson, 8 slides | reading 1, interactive 6, exit 1 | `node scripts/mitti-cli.js run external-areas-with-air-blower-manual-equipment` | Phase 1 does not submit. No quiz slides. No video, upload, or signature. |
| Green Cleaning 2025 | 1 lesson, 4 slides | reading 1, interactive 2, exit 1 | `node scripts/mitti-cli.js run green-cleaning-2025` | Phase 1 does not submit. No quiz slides. No video, upload, or signature. |
| Heights and Ladders | 1 lesson, 5 slides | reading 1, interactive 3, exit 1 | `node scripts/mitti-cli.js run heights-and-ladders` | Phase 1 does not submit. No quiz slides. No video, upload, or signature. |
| How to wear the vacuum backpack correctly | 1 lesson, 9 slides | reading 2, interactive 6, exit 1 | `node scripts/mitti-cli.js run how-to-wear-the-vacuum-backpack-correctly` | Phase 1 does not submit. No quiz slides. No video, upload, or signature. |
| Internal and Fire Stair Cleaning | 1 lesson, 6 slides | reading 2, interactive 3, exit 1 | `node scripts/mitti-cli.js run internal-and-fire-stair-cleaning` | Phase 1 does not submit. No quiz slides. No video, upload, or signature. |
| Maintenance Reporting Practices | 1 lesson, 4 slides | reading 1, interactive 2, exit 1 | `node scripts/mitti-cli.js run maintenance-reporting-practices` | Phase 1 does not submit. No quiz slides. No video, upload, or signature. |
| Office and Tenant | 1 lesson, 4 slides | reading 2, interactive 1, exit 1 | `node scripts/mitti-cli.js run office-and-tenant` | Phase 1 does not submit. No quiz slides. No video, upload, or signature. |
| Sharps Handling | 1 lesson, 6 slides | reading 2, interactive 3, exit 1 | `node scripts/mitti-cli.js run sharps-handling` | Phase 1 does not submit. No quiz slides. No video, upload, or signature. |
| Slip, Trip and Fall | 1 lesson, 6 slides | reading 1, interactive 4, exit 1 | `node scripts/mitti-cli.js run slip-trip-and-fall` | Phase 1 does not submit. No quiz slides. No video, upload, or signature. |
| Spill Response | 1 lesson, 6 slides | reading 1, interactive 4, exit 1 | `node scripts/mitti-cli.js run spill-response` | Phase 1 does not submit. No quiz slides. No video, upload, or signature. |
| Stainless Steel Cleaning | 1 lesson, 4 slides | reading 1, interactive 2, exit 1 | `node scripts/mitti-cli.js run stainless-steel-cleaning` | Phase 1 does not submit. No quiz slides. No video, upload, or signature. |
| Use of Microfibre | 1 lesson, 7 slides | reading 3, interactive 3, exit 1 | `node scripts/mitti-cli.js run use-of-microfibre` | Phase 1 does not submit. No quiz slides. No video, upload, or signature. |
| Use of Microfibre (Reoccurring Courses DE) | 1 lesson, 7 slides | reading 3, interactive 3, exit 1 | `node scripts/mitti-cli.js run use-of-microfibre-de` | Phase 1 does not submit. No quiz slides. No video, upload, or signature. |
| Waste Management | 1 lesson, 7 slides | reading 2, interactive 3, quiz 1, exit 1 | `node scripts/mitti-cli.js run waste-management` | Phase 1 does not submit. Quiz slides: 1. No video, upload, or signature. |
| Wet Mopping and Wet Weather Cleaning | 2 lessons, 10 slides | reading 3, interactive 5, exit 2 | `node scripts/mitti-cli.js run wet-mopping-and-wet-weather-cleaning` | Phase 1 does not submit. No quiz slides. No video, upload, or signature. |

`list` and `show` still read the live account. Client names and this snapshot live in `tests/data/induction-catalog.json`.

## Tests

```bash
npm test
```

The tests cover credential loading, slide classification, the read-only plan, Cloud Run argument parsing, and a check that no file contains a real password. They do not log in.

## Cloud Run

The container command is `node commands/cloud/run-job.js`. Pass the induction or command as job args. Deploy notes, including project `cbr-automation-510513` and region `australia-southeast1`, are in `HANDOFF.md`.
