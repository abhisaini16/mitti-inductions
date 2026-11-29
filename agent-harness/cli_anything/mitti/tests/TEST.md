# TEST.md — cli-anything-mitti test plan

## Unit (offline, `test_core.py`) — run always
`~/.venvs/cli-anything-mitti/bin/pytest -q cli_anything/mitti/tests`
- protowire: encode → frame → unframe → decode round trip; varints.
- redact: sensitive keys, remembered secret values and signed URL queries are scrubbed.
- guard: every training-progress write (Interactions, lesson/slide progress, attempt, game, stars, Brain Boost),
  logout, Knock seen/identify, user PUT/PATCH, and write/token/subscribe RPCs are refused; reads, login and the
  reset POST are allowed.
- logins.pick: default Abhi, partial name, email, ambiguous and missing; `public()` has no password.
- training.course_state: done / expired / overdue / in-progress / not-started.
- inductions.types: counts, relative due rule from library, expiry median, client mapping, find_type.
- flows.slide_step: quiz slides give a question count and never answers/correct flags.
- password reset: dry run makes no network call; CLI refuses without `--yes`.
- CLI (CliRunner, mocked client): `--json status`, `accounts list` never shows passwords, `rpc` refuses writes.

## Live E2E (`test_full_e2e.py`) — opt-in, Abhi's login, read-only
`MITTI_E2E=1 ~/.venvs/cli-anything-mitti/bin/pytest -q cli_anything/mitti/tests/test_full_e2e.py`
status, courses, certificates list + one PDF download (checks `%PDF`), inductions list + flow, profile has no token
material, reset-password dry run only.

## Results (2026-11-30 AEDT)
- Unit: 34 passed.
- E2E: 6 passed in 32 s.
