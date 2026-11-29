"""Everything else Abhi's account can see, outside Training. All read-only."""
from __future__ import annotations

from typing import Any

import requests

from cli_anything.mitti.core.client import MittiClient, MittiError
from cli_anything.mitti.core.protowire import strings


def _ts(v: Any) -> str | None:
    """protobuf Timestamp {1: seconds, 2: nanos} → ISO."""
    import datetime as dt
    if isinstance(v, dict) and isinstance(v.get("1"), int):
        return dt.datetime.fromtimestamp(v["1"], dt.timezone.utc).isoformat().replace("+00:00", "Z")
    return None


def _items(msg: dict, key: str = "1") -> list:
    v = msg.get(key)
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


def profile(c: MittiClient) -> dict:
    me = c.whoami()
    uid = c.user_uuid()
    out = {
        "userId": me.get("user_id"),
        "organisationId": me.get("organisation_id"),
        "name": f"{me.get('firstname', '')} {me.get('lastname', '')}".strip(),
        "email": me.get("email"),
        "hasMobile": bool(me.get("mobile_phone")),
    }
    try:
        info = c.public("/accounts/user/v1/user:GetMyInfo") or {}
        out.update({"dateFormat": info.get("date_format"), "timeFormat": info.get("time_format"), "language": info.get("language")})
    except MittiError:
        pass
    try:
        org = c.rpc("s12.accounts.organisation.v1.OrganisationService/GetOrganisation")
        out["organisation"] = (org.get("1") or {}).get("2")
    except MittiError:
        pass
    try:
        u = (c.rpc("s12.accounts.organisation.v1.OrganisationService/GetUser", [(1, uid), (2, [(1, 1)])]).get("1") or {})
        out["timezone"] = u.get("5")
        out["createdAt"] = _ts(u.get("13"))
    except MittiError:
        pass
    try:
        ps = c.rpc("s12.permissions.v1.PermissionsService/GetAssignedPermissionSets", [(1, uid)])
        sets = _items(ps)
        out["permissionSets"] = [{"name": (s.get("2") or {}).get("3"), "description": (s.get("2") or {}).get("4")} for s in sets if isinstance(s, dict)]
    except MittiError:
        pass
    try:
        hm = c.hippo("users/me") or {}
        out["training"] = {"administrator": hm.get("userIsAdministrator"), "roles": hm.get("userRoles"), "permissions": hm.get("userPermissions")}
    except MittiError:
        pass
    out["groups"] = groups_for_me(c)
    return out


def groups_for_me(c: MittiClient) -> list[str]:
    try:
        g = c.rpc("s12.groups.v1.GroupsService/GetGroupsForUser", [(1, c.user_uuid()), (4, [(2, 11)])])
        return [x.get("2") for x in _items(g) if isinstance(x, dict) and x.get("2")]
    except MittiError:
        return []


def permissions(c: MittiClient) -> dict:
    j = c.app("/api/v2/permissions") or {}
    role = next(iter(j.values()), {}) if isinstance(j, dict) else {}
    return {"allowed": sorted(k for k, v in role.items() if v is True), "denied": sorted(k for k, v in role.items() if v is False)}


def devices(c: MittiClient) -> dict:
    uid = c.user_uuid()
    allowance = c.rpc("s12.accounts.organisation.v1.OrganisationService/GetUserDeviceAllowance", [(1, uid)])
    devs = c.rpc("s12.accounts.organisation.v1.OrganisationService/GetUserDevices", [(1, uid)])
    return {"allowance": allowance, "devices": _items(devs)}


def notifications(c: MittiClient, limit: int = 50) -> list[dict]:
    """In-app notifications (Knock feed). Read only: never marks anything seen/read."""
    me = c.whoami()
    knock = me.get("knock_info") or {}
    tok = c.rpc("s12.notifications.v1.KnockUserTokenService/GetKnockUserToken", internal=True)
    user_token = next((s for s in strings(tok) if len(s) > 40), None)
    if not (knock.get("public_api_key") and knock.get("in_app_channel_id") and user_token):
        raise MittiError("Notifications aren't available for this account.")
    from cli_anything.mitti.core import redact
    redact.remember(user_token, knock.get("public_api_key"))
    url = f"{knock.get('server_url', 'https://api.knock.app')}/v1/users/{me.get('user_id')}/feeds/{knock['in_app_channel_id']}"
    r = requests.get(url, params={"page_size": min(limit, 50), "archived": "exclude"}, headers={"Authorization": f"Bearer {knock['public_api_key']}", "X-Knock-User-Token": user_token, "accept": "application/json"}, timeout=30)
    c.requests_made += 1
    if r.status_code != 200:
        raise MittiError(f"Notifications feed → HTTP {r.status_code}")
    out = []
    for e in (r.json().get("entries") or [])[:limit]:
        blocks = e.get("blocks") or []
        text = " ".join((b.get("rendered") or b.get("content") or "") for b in blocks if isinstance(b, dict))
        out.append({"id": e.get("id"), "at": e.get("inserted_at"), "seen": bool(e.get("seen_at")), "read": bool(e.get("read_at")), "workflow": (e.get("source") or {}).get("key"), "text": _strip_html(text)[:300]})
    return out


def _strip_html(s: str) -> str:
    import re
    import html
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s or ""))).strip()


def heads_up(c: MittiClient) -> list[dict]:
    j = c.rpc("s12.announcements.v1.HeadsUpService/ListHeadsUps", [(3, 3), (4, 2), (5, "")])
    out = []
    for h in _items(j):
        if not isinstance(h, dict):
            continue
        st = h.get("7") if isinstance(h.get("7"), dict) else {}
        out.append({"id": h.get("1"), "title": h.get("2"), "publishedAt": _ts(h.get("3")), "author": h.get("5"), "acknowledged": st.get("1") == 1, "acknowledgedAt": _ts(st.get("2")), "views": h.get("10")})
    return out


def documents(c: MittiClient) -> dict:
    """Documents (org document library, root folder) + this user's own uploaded documents."""
    uid = c.user_uuid()
    out: dict[str, Any] = {}
    try:
        root = c.rpc("s12.documents.v1.DocumentsService/GetNodeChildren", [(2, 25), (5, [(1, 6), (2, 1)])])
        nodes = [n for n in _items(root) if isinstance(n, dict)]
        out["library"] = [{"id": n.get("1"), "name": next((s for s in strings(n) if not _is_id(s)), None)} for n in nodes]
        out["libraryTotal"] = root.get("4", len(nodes))
    except MittiError as e:
        out["library"] = {"error": str(e)}
    try:
        types = c.rpc("s12.userdocuments.v1.DocumentTypesService/ListDocumentTypes", [(1, 1), (4, [(1, ""), (2, 200)])])
        tl = [t for t in _items(types, "3") if isinstance(t, dict)]
        out["documentTypes"] = [t.get("2") for t in tl]
        docs = c.rpc("s12.userdocuments.v1.UserDocumentsService/GetDocuments", [(2, 200), (5, 2), (6, [(4, [(1, t.get("1")) for t in tl])]), (7, [(1, [(1, uid)])])]) if tl else {}
        out["myDocuments"] = [{"strings": [s for s in strings(d) if not _is_id(s)][:6]} for d in _items(docs) if isinstance(d, dict)]
    except MittiError as e:
        out["myDocuments"] = {"error": str(e)}
    return out


def _is_id(s: str) -> bool:
    import re
    return bool(re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|[a-z]+_[0-9a-f]{32}|[0-9a-f]{24,64}", s or ""))


def companies(c: MittiClient) -> list:
    j = c.rpc("s12.contractors.v1.ContractorsService/ListUserCompanies", [(1, [(1, c.user_uuid()), (2, 11)])])
    return [[s for s in strings(x) if not _is_id(s)] for x in _items(j)]


def attendance(c: MittiClient) -> list:
    j = c.rpc("s12.attendance.v1.AttendanceService/ListHistoricAttendance", [(1, [(1, [(2, [(3, 1)])]), (3, c.user_uuid())]), (2, 1)])
    return [{"strings": [s for s in strings(x) if not _is_id(s)], "at": _ts(x.get("3")) if isinstance(x, dict) else None} for x in _items(j)]


def counts(c: MittiClient) -> dict:
    out: dict[str, Any] = {}
    for key, m in [("actionsInOrg", "s12.tasks.v1.ActionsService/GetOrgActionCount"), ("inspections", "s12.inspections.v1.InspectionService/GetInspectionsCount"), ("schedules", "s12.scheduling.v1.SchedulingService/GetSchedulesCount"), ("headsUpIncomplete", "s12.announcements.v1.HeadsUpService/GetIncompleteHeadsUpsCount")]:
        try:
            r = c.rpc(m, [(6, 1)] if "Inspections" in m else [])
            out[key] = r.get("1", 0) if isinstance(r.get("1", 0), int) else 0
        except MittiError as e:
            out[key] = None
    return out


def analytics_reports(c: MittiClient) -> list[dict]:
    j = c.rpc("s12.analytics.v1.AnalyticsBuilderService/ListReports")
    return [{"id": r.get("1"), "name": r.get("2"), "createdAt": _ts(r.get("5")), "owner": r.get("7")} for r in _items(j) if isinstance(r, dict)]


# public-API feeds: org-wide data this account can see
def org_groups(c: MittiClient) -> list[dict]:
    return [{"id": g.get("id"), "name": g.get("name")} for g in c.feed("groups")]


def org_sites(c: MittiClient) -> list[dict]:
    return [{"id": s.get("id"), "name": s.get("name"), "label": s.get("meta_label"), "parentId": s.get("parent_id")} for s in c.feed("sites") if not s.get("deleted")]


def org_users(c: MittiClient, search: str | None = None, limit: int | None = None) -> list[dict]:
    needle = (search or "").lower()
    rows = c.feed("users", limit=None if needle else limit)
    out = [{"id": u.get("id"), "name": f"{u.get('firstname', '')} {u.get('lastname', '')}".strip(), "email": u.get("email"), "active": u.get("active"), "lastSeenAt": u.get("last_seen_at"), "seat": u.get("seat_type")} for u in rows]
    if needle:
        out = [u for u in out if needle in (u["name"] or "").lower() or needle in (u["email"] or "").lower()]
    return out[:limit] if limit else out


def actions(c: MittiClient, mine: bool = False, limit: int | None = None) -> list[dict]:
    rows = c.feed("actions", limit=None if mine else limit)
    if mine:
        me = c.whoami().get("user_id")
        assigned = {a.get("action_id") for a in c.feed("action_assignees") if a.get("assignee_id") == me}
        rows = [r for r in rows if r.get("id") in assigned or r.get("creator_user_id") == me]
    out = [{"id": r.get("id"), "title": r.get("title"), "status": r.get("status"), "priority": r.get("priority"), "dueAt": r.get("due_date"), "createdBy": r.get("creator_user_name"), "createdAt": r.get("created_at")} for r in rows]
    return out[:limit] if limit else out


def templates(c: MittiClient) -> list[dict]:
    return [{"id": t.get("id"), "name": t.get("name"), "archived": t.get("archived"), "owner": t.get("owner_name"), "modifiedAt": t.get("modified_at")} for t in c.feed("templates")]


def inspections(c: MittiClient, limit: int = 100) -> list[dict]:
    j = c.public("/audits/search", {"field": ["audit_id", "modified_at", "template_id"], "limit": limit}) or {}
    return j.get("audits") or []


def schedules(c: MittiClient) -> list[dict]:
    return c.feed("schedules")
