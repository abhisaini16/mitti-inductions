"""Keep secrets out of every output path: tokens, JWTs, hashes, passwords, signed URL queries."""
from __future__ import annotations

import re
from typing import Any

SENSITIVE_KEY = re.compile(r"(pass(word)?|token|jwt|hmac|secret|api_?key|kustomer_hash|knock_info|authorization|cookie|signature|credential)", re.I)
SIGNED_QUERY = re.compile(r"(https?://[^\s\"'?]+)\?[^\s\"']*(X-Amz-|Signature=|Expires=|Key-Pair-Id=|sig=|token=|Policy=)[^\s\"']*", re.I)
_SECRETS: set[str] = set()


def remember(*values: str | None) -> None:
    """Register values (passwords, tokens) that must never appear in output."""
    for v in values:
        if v and len(v) >= 4:
            _SECRETS.add(v)


def scrub_text(text: str) -> str:
    out = SIGNED_QUERY.sub(lambda m: f"{m.group(1)}?[signed]", text)
    for s in sorted(_SECRETS, key=len, reverse=True):
        if s in out:
            out = out.replace(s, "[redacted]")
    return out


def scrub(value: Any) -> Any:
    """Recursively drop sensitive keys and redact secrets / signed URLs in strings."""
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if isinstance(k, str) and SENSITIVE_KEY.search(k) and not k.lower().endswith(("_count", "url_present")):
                out[k] = "[redacted]" if v not in (None, "", False) else v
            else:
                out[k] = scrub(v)
        return out
    if isinstance(value, list):
        return [scrub(v) for v in value]
    if isinstance(value, str):
        return scrub_text(value)
    return value
