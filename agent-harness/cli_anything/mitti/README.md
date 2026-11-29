# cli-anything-mitti

Read-only, agent-native CLI for Mitti (app.mitti.com / SafetyCulture), built with the CLI-Anything harness
methodology (https://github.com/HKUDS/CLI-Anything). See `../../MITTI.md` (SOP), `skills/SKILL.md` (commands),
`../../../docs/mitti-api.md` (endpoint map) and `../../../docs/induction-flows.md` (per-induction steps).

```
python3 -m venv ~/.venvs/cli-anything-mitti && ~/.venvs/cli-anything-mitti/bin/pip install -e agent-harness
ln -sf ~/.venvs/cli-anything-mitti/bin/mitti ~/.local/bin/mitti
mitti status            # as Abhi
mitti --json courses
mitti                   # REPL
```
Logins come from the `mitti-logins` GCP secret (or `--logins FILE` / `MITTI_LOGINS_FILE`). Passwords and tokens are
never printed. The only write is `reset-password … --yes`.
