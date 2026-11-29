"""Read-only guard. Every outbound request goes through allow(); anything that could start, answer,
complete or progress training (or change profiles/passwords) is refused, even if a caller asks."""
from __future__ import annotations

import re

READ_RPC = re.compile(r"^s12\.[\w.]+/(Get|List|Search|Count|Check|WhoAmI|IdentityLoginInfo|BatchGet|Query|Fetch|Find|Describe|Lookup|Resolve|Has|Can)\w*$")
# Methods that look like reads by name but mint tokens or have side effects: never allowed via `rpc`.
RPC_DENY = re.compile(r"(Token|Generate|Subscribe|Track|SignedURL|Signed_?Url)")
# Training (EdApp "hippo") paths that write progress. Documented in docs/mitti-api.md, never wrapped.
TRAINING_WRITE = re.compile(r"/training/hippo/api/(Interactions|lesson-progress(?!/attempts$|/notifications$)|slide-progress|game|stars/|brainboost|sociallearning|peerAuthoring|discussions/.+/posts|app/discussions|assessments/.+/(posts|progress)|app/assessments|rapid-refresh/.+/sessions|group-training)", re.I)
PASSWORD_RESET = re.compile(r"^https://app\.(mitti|safetyculture)\.com/api/v2/passwordreset$")


class ReadOnlyError(PermissionError):
    pass


# Strict mode (used by `mitti run`): only GET/HEAD, the login POST and read-named RPCs. Even the password-reset
# POST and the users/search POST are refused while it is on. It cannot be switched off from the CLI.
STRICT = False


class strict_read_only:
    def __enter__(self):
        global STRICT
        self._prev, STRICT = STRICT, True
        return self

    def __exit__(self, *exc):
        global STRICT
        STRICT = self._prev
        return False


def allow(method: str, url: str, rpc: str | None = None, internal: bool = False) -> None:
    """internal=True lets the CLI's own code call token-minting getters (e.g. the notifications feed token),
    which are never exposed through `mitti rpc` and whose results are never printed."""
    m = method.upper()
    if STRICT:
        base = url.split("?")[0]
        if rpc is not None:
            if READ_RPC.match(rpc) and not RPC_DENY.search(rpc.split("/", 1)[1]):
                return
            raise ReadOnlyError(f"{rpc} refused: strict read-only mode (mitti run).")
        if m in ("GET", "HEAD") or (m == "POST" and base in ("https://api.safetyculture.io/auth", "https://api.mitti.com/auth")):
            return
        raise ReadOnlyError(f"{m} {base} refused: strict read-only mode (mitti run).")
    if rpc is not None:
        if not READ_RPC.match(rpc) or (not internal and RPC_DENY.search(rpc.split("/", 1)[1])):
            raise ReadOnlyError(f"{rpc} is not a read-only method; the mitti CLI won't call it.")
        return
    if m in ("GET", "HEAD"):
        if TRAINING_WRITE.search(url.split("?")[0]) and m != "GET":
            raise ReadOnlyError("Training progress endpoints are never written.")
        return
    if m == "POST" and url.split("?")[0] in ("https://api.safetyculture.io/auth", "https://api.mitti.com/auth"):
        return  # login (password grant)
    if m == "POST" and PASSWORD_RESET.match(url):
        return  # the one allowed write: ask Mitti to email a password-reset link
    if m == "POST" and url.split("?")[0].endswith("/users/search"):
        return  # public API user search is a read with a JSON filter body
    raise ReadOnlyError(f"{m} {url.split('?')[0]} is blocked: the mitti CLI is read-only (plus password-reset requests).")
