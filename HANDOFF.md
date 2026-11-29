# Handoff

## Current state

Phase 1 is a read-only Node CLI. It can log in to Mitti and list, show, and plan every induction assigned to one cleaner, and it can audit every cleaner in a logins file. It does not answer quizzes, post progress, upload documents, or mark anything complete.

Explored on 18 November 2026 from this cloud environment.

- Login works. Email and password go through Auth0 at `auth.safetyculture.com`, then the app lands on a regional host such as `https://app.au.safetyculture.com` or `https://app.au.mitti.com/home`. `https://mitti.com.au` is the marketing site and redirects to `https://mitti.com/`.
- No captcha and no 2FA appeared.
- The account is Abhi Abhi, role Cleaner, organisation Dimeo Cleaning Services.
- Groups: Branch - Cleaner (SP), Dimeo DE Onboarding, Dimeo SPE Onboarding.
- Credentials wallet is empty. Credential types visible in the API were Employee ID and SC Lite. Nothing was uploaded.
- The native Inductions player has zero assignments. The CLI now has a read-only `run` command for 33 Dimeo course types. Eight were completed on the original cleaner login. The other 25, including both Use of Microfibre assignments, were read with GET requests from other Dimeo assignments. Progress timestamps were the same before and after those reads.
- Training manage is permission denied for this role.
- Home showed 12 inspections remaining. They were not opened. They are not induction courses.
- Lesson structure was read with `GET /api/v3/training/hippo/api/lessons/sync?ids=<one id>`. A sample lesson progress record was unchanged after those reads (same completed timestamp).

The password is not stored in this repo. Set `MITTI_EMAIL` and `MITTI_PASSWORD`, or mount the `mitti-logins` JSON.

## How to run locally

```bash
npm install
npx playwright install chromium
export MITTI_EMAIL='you@example.com'
export MITTI_PASSWORD='from-secret-manager'
node scripts/mitti-cli.js login
node scripts/mitti-cli.js list
node scripts/mitti-cli.js show dimeo-induction-for-service-partners
node scripts/mitti-cli.js run dimeo-induction-for-service-partners
node scripts/mitti-cli.js audit --logins /path/to/mitti-logins.json
node scripts/mitti-cli.js list --logins /path/to/mitti-logins.json --login-name "Example Cleaner"
node commands/cloud/run-job.js audit --logins /path/to/mitti-logins.json
npm test
```

`run` prints the slide plan and exits 0. The summary line says `not submitted`.

`audit` is read-only. It logs in as each `{name, email, password}` with a new browser context, lists that cleaner's inductions, and prints `all complete`, `needs N`, or `login failed`. The last line is `✅` when every login worked, including cleaners who still need inductions. It is `❌` when any login fails. Set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` to send that same summary; leave either unset and Telegram is skipped. Do not commit a real logins file. `tests/data/mitti-logins.example.json` is fake.

Chrome already installed:

```bash
export MITTI_BROWSER_CHANNEL=chrome
```

Several cleaners later:

```bash
export MITTI_LOGINS_FILE=/path/to/mitti-logins.json
export MITTI_LOGIN=abhi
node scripts/mitti-cli.js list
```

The example file `tests/data/mitti-logins.example.json` is fake.

## Deploy notes

Cloud Run Job name: `mitti-induction`

Project: `cbr-automation-510513`

Region: `australia-southeast1`

Image base: `mcr.microsoft.com/playwright:v1.49.1-noble` (Node 20, Playwright, Chromium).

Container command: `node commands/cloud/run-job.js`

Job args are the CLI command or a script path:

```bash
gcloud run jobs execute mitti-induction \
  --project cbr-automation-510513 \
  --region australia-southeast1 \
  --args=list
```

```bash
gcloud run jobs execute mitti-induction \
  --project cbr-automation-510513 \
  --region australia-southeast1 \
  --args=run,dimeo-induction-for-service-partners
```

```bash
gcloud run jobs execute mitti-induction \
  --project cbr-automation-510513 \
  --region australia-southeast1 \
  --args=scripts/run-jll-induction.js
```

```bash
gcloud run jobs execute mitti-induction \
  --project cbr-automation-510513 \
  --region australia-southeast1 \
  --args=audit,--logins,/secrets/mitti-logins
```

Add `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` as secrets or env vars when the audit summary should be delivered. The CLI skips Telegram when either value is missing.

Secret Manager secret: `mitti-logins`, a JSON list of `{name, email, password}`. Mount it as a file and set `MITTI_LOGINS_FILE` to that path. Give the job at least 2Gi memory and a task timeout long enough for Playwright plus the course (15 minutes is a reasonable start). Logs are stdout. Exit 0 on success, 1 on failure. The last human line is `✅` or `❌` so a later Telegram step can forward it.

Deployed on 19 November 2026 (see "Live deployment" below). The original suggested shape was:

```bash
gcloud run jobs deploy mitti-induction \
  --project cbr-automation-510513 \
  --region australia-southeast1 \
  --source . \
  --memory 2Gi \
  --task-timeout 15m \
  --set-env-vars MITTI_LOGINS_FILE=/secrets/mitti-logins \
  --set-secrets /secrets/mitti-logins=mitti-logins:latest
```

Use the command that matches how the other CBR jobs mount secrets if that flag differs.

## Live deployment (19 November 2026)

- Cloud Run Job `mitti-induction`, image `australia-southeast1-docker.pkg.dev/cbr-automation-510513/mitti/mitti-induction:<commit>`, 1 vCPU / 2Gi, task timeout 45m, no retries, service account `mitti-runner`. On demand only, no Cloud Scheduler. Default args `list --login Abhi`.
- Mounts: secret `mitti-logins` at `/secrets/mitti-logins` (`MITTI_LOGINS_FILE` points there). `TELEGRAM_BOT_TOKEN` = secret `mitti-telegram-token` (@Inductions_dimeo_bot). `TELEGRAM_CHAT_ID` = the existing secret `telegram-chat-id` (Abhi's Telegram account, same as the Dimeo bot).
- `commands/cloud/run-job.js` runs the command, prints its output, then posts the same output to Telegram (`REPLY_TO_CHAT_ID` if the bot set one, else `TELEGRAM_CHAT_ID`). The child CLI never sees the token, so `audit` doesn't double-post and a Telegram failure doesn't change the exit code.
- Cloud Run service `mitti-bot` (`cloud/telegram-bot/`, node:20-slim, 256Mi, min instances 0, max 2), service account `mitti-bot` (reads the three secrets, `roles/run.developer` on the job only). Webhook protected by secret `mitti-webhook-secret` and the allowed chat id. Buttons: "Audit all cleaners" (`audit --logins /secrets/mitti-logins`) and "List my inductions" (`list --login Abhi`); also `/audit`, `/list`, `/menu`.
- `mitti-logins` was built from sheet `Inductions` of `Anshika_Mitchell_Inductions.xlsx` (rows without a usable password skipped) plus Abhi's own login. Add a cleaner: download the JSON to a private temp file, edit, `gcloud secrets versions add mitti-logins --data-file=<file>`, delete the file.
- Redeploy: `bash cloud/deploy.sh`. Webhook: `TELEGRAM_BOT_TOKEN=... WEBHOOK_SECRET=... node cloud/telegram-bot/set-webhook.js <service-url>` (values from Secret Manager, never on the command line).

Trigger by hand:

```bash
gcloud run jobs execute mitti-induction --project cbr-automation-510513 --region australia-southeast1 \
  --args=audit,--logins,/secrets/mitti-logins
gcloud run jobs execute mitti-induction --project cbr-automation-510513 --region australia-southeast1 \
  --args=list,--login,Abhi
```

Audit pacing and filtering: `audit` waits about 5 seconds plus 0–2 seconds of random jitter between cleaner logins (`--delay <s>` / `--jitter <s>`, or env `MITTI_AUDIT_DELAY` / `MITTI_AUDIT_JITTER`). `--login-name "Name One,Name Two"` (or `--login`) limits an audit to those cleaners. Quick check of two cleaners without messaging Abhi:

```bash
gcloud run jobs execute mitti-induction --project cbr-automation-510513 --region australia-southeast1 \
  --args='^;^audit;--logins;/secrets/mitti-logins;--login-name;Ugyen Zeppa,Tenzin Zangpo' --update-env-vars REPLY_TO_CHAT_ID=0
```

## What works

- `login`, `list`, `show`, `profile`, and `certificates` against the live account.
- `run <slug>` and `scripts/run-<slug>.js` build a read-only plan from the live lesson payloads.
- `audit --logins <file.json>` and `commands/cloud/run-job.js audit --logins <file.json>` check each cleaner in a fresh browser context.
- Optional Telegram delivery for the audit summary via `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`.
- `--json` returns one object with `ok` and `summary`.

## What is blocked

- Phase 1 refuses to submit. The browser aborts every non-GET request under `/api/v3/training/`, so lesson, slide, and course progress cannot be posted.
- There is no in-progress or not-started induction on this account, so a completion run has nothing new to finish unless someone is assigned a new course or an existing one is reset. Resetting would change the account and was not done.
- Interactive and quiz slides (multiple choice, true/false, survey, comparison, categorise, drag-to-match, and the others in the table) only advance inside the lesson player. Answer keys were not stored.
- Two completed courses have score 0 and still have certificates (Code of Conduct 2026, Dental Syringe Disposal). Completion is lesson progress, not a high score. That is an observation, not a licence to skip the slides.
- No upload, signature, ID check, captcha, or 2FA on the mapped courses. If a later course adds a credential upload, stop. The original cleaner's wallet is empty and was not changed.
- Training manage is denied, so the other organisation courses (the library response showed 384) are not commands.

## Induction table

33 courses. The first eight were on the original cleaner account. The rest were read from other Dimeo assignments with GET lesson sync only. `use-of-microfibre-de` is the second Use of Microfibre assignment, in Reoccurring Courses (DE).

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

Per-induction scripts are `scripts/run-<slug>.js`. The cloud entry point accepts that path or `run <slug>`.

## Phase 2

Actual completion needs all of the following, and still must not run until someone asks for it:

1. A rule for courses that are already complete. Do not click retake or reset. Only drive a course that is assigned and not completed.
2. A Playwright player for each slide template: multiple choice, true/false, survey, missing word, circle-the-answer, comparison, categorise, reveal, expandable list, scratch-to-reveal, connect, drag-to-match, chat, list, reading (next), and exit. Reading slides are advanced. Quiz and interactive slides need a real answer path. Do not hard-code keys from a completed attempt.
3. Keep the POST guard until that player exists, then allow progress writes only for the in-progress course being driven.
4. Stop if a step is an upload, signature, ID document, captcha, or 2FA.
5. Mount `mitti-logins` and pass `MITTI_LOGIN` when more than one cleaner is in the file.
6. `audit` already sends its summary to Telegram when `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` are set. A completion job can use the same pair.
