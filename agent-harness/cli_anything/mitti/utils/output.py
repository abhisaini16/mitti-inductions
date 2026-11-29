"""JSON / human output (CLI-Anything convention: every command honours the root --json flag).
Everything is passed through redact.scrub() first, so tokens and passwords can't be printed."""
from __future__ import annotations

import json
import sys
from typing import Any, Callable

from cli_anything.mitti.core.redact import scrub, scrub_text

USE_JSON: bool = False


def out(data: Any, human: Callable[[Any], str] | None = None) -> None:
    data = scrub(data)
    if USE_JSON:
        print(json.dumps(data, indent=2, default=str))
    elif human:
        print(scrub_text(human(data)).rstrip("\n"))
    else:
        print(json.dumps(data, indent=2, default=str))


def err(message: str, code: int = 1) -> None:
    message = scrub_text(message)
    if USE_JSON:
        print(json.dumps({"ok": False, "error": message}), file=sys.stderr)
    else:
        print(f"  \033[38;5;196m✗\033[0m {message}", file=sys.stderr)
    raise SystemExit(code)


def table(headers: list[str], rows: list[list[Any]]) -> str:
    rows = [["" if v is None else str(v) for v in r] for r in rows]
    w = [max([len(h)] + [len(r[i]) for r in rows]) for i, h in enumerate(headers)]
    w = [min(x, 60) for x in w]
    fmt = lambda r: "  ".join((c[: w[i] - 1] + "…" if len(c) > w[i] else c).ljust(w[i]) for i, c in enumerate(r))
    return "\n".join([fmt(headers), "  ".join("─" * x for x in w)] + [fmt(r) for r in rows])
