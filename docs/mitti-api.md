# Mitti (SafetyCulture) — page, menu and API map

Mapped on 2026-11-29/30 (AEDT) from **Abhi's own learner login only** ("Abhi Abhi", org *Dimeo Cleaning Services*,
permission set *Cleaner*). Mitti is a white-label of SafetyCulture (app.mitti.com → app.au.safetyculture.com for this
org; training is SafetyCulture Training, formerly EdApp, served by "hippo"). Everything here was reached read-only.
The CLI that wraps it is `agent-harness/` (`mitti` / `cli-anything-mitti`). No passwords, tokens or signed URLs appear
in this file.

## 1. Auth

| Step | Request | Notes |
|---|---|---|
| Login | `POST https://api.safetyculture.io/auth` form `username`, `password`, `grant_type=password` | returns `access_token` (bearer). ~1–3 s. Same token works on every host below. |
| Errors | 400/401 `Username and password did not authenticate.` · 429 `Too many requests` (per-account throttle) · 403 `Access to the SafetyCulture API requires an eligible subscription` (account in an org without API access) | |
| Browser login | `POST {APP}/api/v3/identity/v1/authentication:LoginType` then the hosted login form | only the browser uses this; CLI does not. |
| Logout | `DELETE {APP}/api/v2/user/logout` | **write — never called** |
| Password reset | `POST https://app.mitti.com/api/v2/passwordreset` JSON `{"name": "<email>"}` | the only write the CLI makes (`mitti reset-password … --yes`). Emails the user a link; does not change the password. |

Hosts: `PUBLIC=https://api.safetyculture.io` (alias api.mitti.com) · `APP=https://app.au.safetyculture.com` (Abhi's
region; app.mitti.com redirects) · `HIPPO={APP}/api/v3/training/hippo/api`.

## 2. Pages and menus (learner view)

Left nav: **Home, AI Assistant, Agents, Templates, Schedules, Inspections, Actions, Training, Documents, Heads Up,
More** → (Assets, Supply, Contractors, Library, Sign On). Account menu: Profile, Devices, Notification settings,
Settings, Log out.

| Page | What a cleaner sees | CLI |
|---|---|---|
| /home | "What's first, Abhi" — up-next training, heads-ups, shortcuts | `status` |
| /ai-assistant, /ai-agents | AI chat / "Meet your agents" marketing pages; nothing account-specific | — |
| /templates/index | 14 inspection templates visible | `templates` |
| /scheduling/assigned-to-me | Schedules assigned to me (empty) | `schedules` |
| /inspections | Inspections (0 for Abhi) | `inspections` |
| /tasks, /actions | Actions — org feed shows 1,759 | `actions [--mine]` |
| /training/learn/home | Training home: assigned courses, progress, certificates, leaderboard, stars | `courses`, `course`, `certificates`, `training-home`, `search`, `library` |
| /training/manage/* | "Oops, you don't have access" | **not reachable** |
| /documents | Document library + my documents (types: Employee ID, SC Lite) | `documents` |
| /heads-up | 2 Heads Ups, both acknowledged | `heads-up` |
| /notifications(/unread) | Knock in-app feed | `notifications` |
| /assets | Assets list (API feed 403 for this role) | not reachable via API |
| /supply | Workwear supply catalogue | — (no account data) |
| /contractor(s), /companies | Contractor companies (none linked to Abhi) | `companies` |
| /content-library/browse | SafetyCulture public content library | `search` |
| /sign-on | Site sign-on (attendance) — "0601-0003 - HCF …" site list | `attendance` |
| /analytics/reports | 2 reports (actions, issues) | `analytics` |
| /account/profile, /profile | name, email, groups, permission set, documents, companies, attendance | `profile [--permissions]` |
| /account/devices | Devices signed in + allowance | `devices` |
| /users, /groups, /sites, /organisation, /permissions, /integrations, /credentials, /onboarding | admin pages; render empty or redirect for a cleaner | `org groups/sites/users` via public feeds |

## 3. Read endpoints the CLI wraps

### 3a. Public API (`PUBLIC`)

| Endpoint | Result for Abhi | CLI |
|---|---|---|
| `GET /accounts/user/v1/user:WhoAmI` | user_id, org_id, names (strip `intercom_jwt`, `kustomer_hash`, `knock_info`) | used by every command |
| `GET /accounts/user/v1/user:GetMyInfo` | profile basics | `profile` |
| `GET /feed/users` (paged `metadata.next_page`) | 16,405 users, 1,000/page | `org users` |
| `GET /feed/groups` | 87 | `org groups` |
| `GET /feed/sites` | 425 | `org sites` |
| `GET /feed/actions` | 1,759 | `actions` |
| `GET /feed/templates` | 14 | `templates` |
| `GET /feed/group_users`, `/feed/site_members`, `/feed/action_assignees`, `/feed/action_timeline_items` | readable | `get` |
| `GET /feed/schedules`, `/feed/inspections`, `GET /audits/search` | empty | `schedules`, `inspections` |
| `GET /feed/issues`, `/feed/assets` | **403** | — |
| `POST /users/search` | read-style search (allowed by guard) | `org users --search` |

### 3b. App REST (`APP`)

`GET /api/v2/permissions` (15 allowed / 63 denied for Cleaner) · `/api/v2/accounts/me` · `/api/v2/userstate` ·
`/api/v2/roles-without-children` · `/api/flagpole/flags`.

### 3c. Training (hippo, `HIPPO`)

| Route | Use | CLI |
|---|---|---|
| `GET course-collections/sync` | assigned collections → course ids, due dates | `courses` |
| `GET courseprogress/sync` | per-course % / completed / score / expiry | `courses`, `status` |
| `GET courses/?pageSize=1000&page=1` | whole library: 399 courses, `isMandatory`, `isRecurring`, `dueBy{type,days}`, `lessonsCount` | `library`, `inductions` |
| `GET courses/{id}/sync` | one course | `course` |
| `GET course/{id}/lessons?versionType=Published` | lesson list — works even for courses not assigned | `course`, `inductions flow` |
| `GET lessons/sync?ids=…` | slide metadata (types, titles, buttons). **403 unless the course is assigned to the caller** | `inductions flow` |
| `GET user-course-certificates` | certificates | `certificates list` |
| `GET user-course-certificates/{courseId}/{userId}/details` | certificate detail | `certificates list` |
| `GET user-course-certificates/{id}/download-link` | signed CDN PDF URL (no auth needed to fetch; never printed) | `certificates download` |
| `GET user-progress/current`, `custom-achievements/sync`, `stars`, `v2/leaderBoard/instance/getAll`, `playlists/sync`, `rapid-refresh/sessions`, `conferences/upcoming`, `banners/sync`, `billing/plan`, `accounts/appFeatures`, `accounts/settings`, `home-screen/for-you/widgets`, `home-screen/up-next/criteria`, `users/me`, `users/sync`, `lesson-progress/attempts`, `lesson-progress/notifications` | training home widgets | `training-home` |
| `GET search/catalog?…` | catalogue search | `search` |

### 3d. s12 gRPC-web (`POST {APP}/api/v3/s12.<pkg>.<Service>/<Method>`)

Headers `content-type: application/grpc-web+proto`, `x-grpc-web: 1`; body = 5-byte frame + protobuf. No public
schemas, so the CLI encodes field numbers directly (`core/protowire.py`) and decodes schema-less. `UUID` below is the
user id `user_<32hex>` reformatted 8-4-4-4-12. JSON content types return 404/415.

| Method | Request fields | Result for Abhi | CLI |
|---|---|---|---|
| `s12.groups.v1.GroupsService/GetGroupsForUser` | `(1,UUID),(4,[(2,11)])` | 3 groups | `profile` |
| `s12.announcements.v1.HeadsUpService/ListHeadsUps` | `(3,3),(4,2),(5,"")` | 2 (acknowledged) | `heads-up` |
| `s12.accounts.organisation.v1.OrganisationService/GetOrganisation` | — | Dimeo Cleaning Services | `org info` |
| `s12.accounts.organisation.v1.OrganisationService/GetUser` | `(1,UUID),(2,[(1,1)])` | profile | `profile` |
| `s12.permissions.v1.PermissionsService/GetAssignedPermissionSets` | `(1,UUID)` | Cleaner ("Cleaner for Training") | `profile` |
| `s12.userdocuments.v1.DocumentTypesService/ListDocumentTypes` | `(1,1),(4,[(1,""),(2,200)])` | Employee ID, SC Lite | `documents` |
| `s12.userdocuments.v1.UserDocumentsService/GetDocuments` (and `GetSettings`) | `(1,UUID)…` | none uploaded | `documents` |
| `s12.analytics.v1.AnalyticsBuilderService/ListReports` | — | 2 | `analytics` |
| `s12.tasks.v1.ActionsService/GetOrgActionCount` (+ `s12.inspections.v1.InspectionService/GetInspectionsCount`, `s12.scheduling.v1.SchedulingService/GetSchedulesCount`, `s12.announcements.v1.HeadsUpService/GetIncompleteHeadsUpsCount`) | — | 1,759 | `status` |
| `s12.accounts.organisation.v1.OrganisationService/GetUserDevices` / `GetUserDeviceAllowance` | `(1,UUID)` | devices | `devices` |
| `s12.contractors.v1.ContractorsService/ListUserCompanies` | `(1,[(1,UUID),(2,11)])` | empty | `companies` |
| `s12.attendance.v1.AttendanceService/ListHistoricAttendance` | `(1,[(1,UUID)…])` | empty | `attendance` |
| `s12.documents.v1.DocumentsService/GetNodeChildren` | `(2,25),(5,[(1,6),(2,1)])` | document library folders | `documents` |
| `s12.notifications.v1.KnockUserTokenService/GetKnockUserToken` | — | Knock user token (internal; never printed) | `notifications` |
| also seen read-only: `IdentityLoginInfo`, `GetUserPermissions`, `GetSubscription(Status)`, `EvalKnownFlags`, `GetMyTeamVisibility`, `GetOrgSettings`, `GetFolderIDsForUser`, `GetFoldersByUsers`, `GetOrgLabels`, `CheckHasCompaniesAccess`, `GetAllSettings`, `GetUserNavigationItems` | | | `rpc <method>` |

### 3e. Notifications (Knock)

`GET {knock server_url}/v1/users/{user_id}/feeds/{in_app_channel_id}` with `Authorization: Bearer <knock public key>`
and `X-Knock-User-Token` from `GetKnockUserToken`. Read-only; the CLI never calls `…/messages/bulk/seen`.

## 4. Write endpoints — documented, **not wrapped**

The CLI guard (`core/guard.py`) only lets through GET/HEAD, read-named RPCs (`Get|List|Search|Count|Check|…`),
`POST /auth`, `POST /users/search` and the password-reset POST. Everything below is refused locally before any
network call.

| Area | Endpoint | What it would do |
|---|---|---|
| Training progress | `POST HIPPO/Interactions`, `/Interactions/batch` | records slide views / answers |
| | `POST HIPPO/lesson-progress`, `/lesson-progress/{id}/attempt`, `/slide-progress`, `/game`, `/stars` | marks lessons/slides done, submits quiz attempts, awards stars |
| | `POST HIPPO/brainboost/sessions`, `…/session-slides` | starts Brain Boost refresher sessions |
| | `POST HIPPO/rapid-refresh/{id}/sessions/{t}`, `group-training/sessions/{id}/attendees` | refresher / group-training attendance |
| | `sociallearning`, `peerAuthoring`, `discussions`, `assessments` posts/comments/progress, `app/discussions`, `app/assessments` | social posts, assessment submissions |
| Notifications | `POST api.knock.app/v1/channels/{id}/messages/bulk/seen`, `PUT api.knock.app/v1/users/{id}` | mark notifications seen; identify user |
| Session | `DELETE APP/api/v2/user/logout`, `POST APP/api/v3/authorization/v1/auth/refresh` | logout / refresh cookie |
| Misc | `s12.assets.v1.AssetsService/SubscribeAssetHierarchyOperations`, `s12.marketplace_store…/TrackCustomerIoEvents`, `s12.integrations.partnerfleet.v1.PartnerFleetService/GenerateToken`, `POST /api/v3/featureflags/v1/eval/flags/known` | streaming subscription, analytics tracking, partner token, flag eval |
| Settings | `POST APP/api/v3/accounts/settings/v1/accounts:GetSetting` | actually a read, but POST — left blocked |

Downloads that are reads but not wrapped: `HIPPO/briefcase-document/{id}/download-link`, `APP/api/v3/media/v1/download/{id}`.

## 5. What could not be reached (Abhi = learner)

- **Training admin** (`/training/manage/*`): "you don't have access" — no course editing, reports, or other users' progress.
- **Public feeds `issues` and `assets`**: 403.
- **Slide-level metadata for courses not assigned to Abhi** (`lessons/sync` 403): 23 of the 33 induction types show
  structure only (lesson list + slide kinds from the 2026-11-18 snapshot), marked "not observed" per slide. Exception: BATTERY-OPERATED EQUIPMENT and Bendigo Bank were read on 2026-11-30 via one assigned cleaner login each (GET metadata only) and are fully mapped; 23 remain structure-only.
- Inspections, schedules, attendance, companies, uploaded documents: reachable but empty for Abhi.
- Admin pages (/users, /groups, /sites, /permissions, /integrations, /credentials): render empty for a cleaner; the
  public feeds above give the same directory data read-only.

## 6. Side effects of the mapping crawl (be aware)

The one-off Playwright crawl (not the CLI) let the web app make two un-guarded calls to Knock: a
`PUT /v1/users/{id}` identify on page loads and **one `POST …/messages/bulk/seen` when /notifications opened, which
marked Abhi's in-app notifications as seen**. No training, inspection, profile or password writes went through — the
crawl guard blocked 46 `Interactions/batch` and 6 `brainboost/sessions` posts, logout, and the other writes in §4.
The CLI itself is HTTP-only and cannot make those calls.

## Appendix A — every request path seen in the read-only browser crawl (Abhi, 2026-11-29)

Method, path and HTTP status only (query strings and bodies dropped). 4,156 requests over 60 pages collapsed to these paths.

| Method | Path | Status |
|---|---|---|
| POST | `/api/v3/featureflags/v1/eval/flags/known` | 200,307 |
| GET | `/api/v3/accounts/user/v1/user:WhoAmI` | 200,307 |
| GET | `/api/v3/authorization/v1/auth/refresh` | 401 |
| POST | `/api/v3/authorization/v1/auth/refresh` | 401 |
| GET | `/api/v3/accounts/user/v1/user:GetMyInfo` | 200,307 |
| POST | `/api/v3/s12.identity.v1.AuthenticationService/IdentityLoginInfo` | 200,307 |
| POST | `/api/v3/s12.permissions.v1.PermissionsService/GetUserPermissions` | 200,307 |
| POST | `/api/v3/s12.subscriptions.v1.SubscriptionsService/GetSubscription` | 200,307 |
| POST | `/api/v3/s12.featureflags.v1.FeatureFlagsService/EvalKnownFlags` | 200 |
| POST | `/api/v3/s12.notifications.v1.KnockUserTokenService/GetKnockUserToken` | 200,307 |
| POST | `/api/v3/s12.accounts.user.v1.UserService/WhoAmI` | 200,307 |
| POST | `/api/v3/s12.directory.v1.Directory/GetMyTeamVisibility` | 200,307 |
| POST | `/api/v3/s12.directory.v1.Directory/GetOrgSettings` | 200,307 |
| POST | `/api/v3/s12.directory.v1.Directory/GetFolderIDsForUser` | 200,307 |
| POST | `/api/v3/s12.directory.v1.Directory/GetOrgLabels` | 200,307 |
| POST | `/api/v3/s12.contractors.v1.ContractorsService/CheckHasCompaniesAccess` | 200,307 |
| POST | `/api/v3/s12.subscriptions.v1.SubscriptionsService/GetSubscriptionStatus` | 200,307 |
| GET | `/api/v2/userstate` | 200,401 |
| POST | `/api/v3/s12.accounts.settings.v1.SettingsService/GetAllSettings` | 200,307 |
| GET | `/api/v2/permissions` | 200,401 |
| GET | `/api/v2/accounts/me` | 200,401 |
| GET | `/api/v2/roles-without-children` | 200,401 |
| POST | `/api/v3/s12.users.v1.UsersService/GetUserNavigationItems` | 200,307 |
| POST | `/api/v3/s12.featureflags.v1.FeatureFlagsService/EvalAnyFlag` | 200 |
| GET | `/api/flagpole/flags` | 200 |
| POST | `/rmkt/collect/977123400/` | 200 |
| POST | `/api/v3/identity/v1/authentication:LoginType` | 200 |
| POST | `/u/login` | 302 |
| POST | `/api/v3/s12.accounts.organisation.v1.OrganisationService/GetOrganisation` | 200 |
| POST | `/api/v3/s12.identity.v1.SsoService/GetSsoStatus` | 200 |
| POST | `/api/v3/s12.restrictions.v1.RestrictionsService/GetUserRestrictions` | 200 |
| POST | `/api/v3/s12.subscriptions.v1.ContractsService/GetUsageSummary` | 200 |
| GET | `/api/v2/assets/{role_id}/{uuid}` | 200 |
| POST | `/api/v3/s12.subscriptions.v1.ContractsService/GetContractsByOrg` | 200 |
| POST | `/api/v3/s12.integrations.app.v1.PartnerIntegrationService/ListInstallations` | 200 |
| GET | `/api/v2/roles/{role_id}` | 200 |
| POST | `/api/v3/s12.restrictions.v1.RestrictionsService/GetUserOrgRestrictionUsageSnapshot` | 200 |
| POST | `/api/v3/s12.home.v1.HomeScreenUI/GetDef` | 200 |
| POST | `/api/v3/s12.home.v1.HomeScreenUI/GetState` | 200 |
| POST | `/api/v3/s12.onboarding.v1.OnboardingService/GetUserOnboardingProfile` | 200 |
| POST | `/ccm/collect` | 200 |
| POST | `/j/collect` | 200 |
| POST | `/g/collect` | 204 |
| GET | `/api/v3/agents/v1/api/memory/threads` | 200 |
| POST | `/api/v3/s12.ai.agents.v1.AgentsService/ListCustomContext` | 200 |
| GET | `/api/v3/agents/v1/api/agents/scAgentV0/runs/active` | 404 |
| POST | `/api/v3/s12.ai.agents.v1.AgentsService/ListTriggers` | 200 |
| POST | `/api/v3/s12.ai.agents.v1.AgentsService/ListCustomAgents` | 200 |
| POST | `/api/v3/s12.ai.agents.v1.AgentsService/ListAvailableTools` | 200 |
| GET | `/api/v3/agents/v1/blueprints` | 200 |
| POST | `/api/v3/s12.templates.pub.v1.TemplateService/ListTemplateBookmarks` | 200 |
| POST | `/api/v3/s12.accounts.organisation.v1.OrganisationService/GetOrganisationGroups` | 200 |
| POST | `/api/v3/s12.templates.pub.v1.TemplateService/ListTemplates` | 200 |
| POST | `/api/v3/s12.templates.v1.TemplateFoldersService/ListTemplateFolders` | 200 |
| POST | `/api/v3/s12.scheduling.v1.SchedulingService/GetSchedulesCount` | 200 |
| POST | `/api/v3/s12.scheduling.v1.SchedulingService/GetAssignedToMe` | 200 |
| POST | `/api/v3/s12.inspections.v1.InspectionService/GetInspectionsCount` | 200 |
| POST | `/api/v3/s12.inspections.v1.InspectionService/GetInspections` | 200 |
| POST | `/api/v3/s12.tasks.v1.CustomerConfigurationService/GetPriorities` | 200 |
| POST | `/api/v3/s12.tasks.v1.CustomerConfigurationService/GetOrgStandaloneActionAccess` | 200 |
| POST | `/api/v3/s12.tasks.v1.CustomerConfigurationService/GetActionEditFieldsConfiguration` | 200 |
| POST | `/api/v3/s12.tasks.v1.CustomerConfigurationService/GetActionStatusConfiguration` | 200 |
| POST | `/api/v3/s12.tasks.v1.CustomerConfigurationService/GetTaskTypeCustomFields` | 200 |
| POST | `/api/v3/s12.tasks.v1.ActionsService/GetActions` | 200 |
| POST | `/api/v3/s12.tasks.v1.ActionsService/GetOrgActionCount` | 200 |
| POST | `/api/v3/s12.training.v1.TrainingService/GetInfraMigrationStatus` | 200 |
| GET | `/api/v3/training/hippo/api/billing/plan` | 200 |
| GET | `/api/v3/training/hippo/api/accounts/appFeatures` | 200 |
| GET | `/api/v3/training/hippo/api/courses/` | 200 |
| GET | `/api/v3/training/hippo/api/accounts/settings` | 200 |
| GET | `/api/v3/training/hippo/api/users/me` | 200 |
| GET | `/api/v3/training/hippo/api/feature-flags` | 200 |
| POST | `/api/v3/s12.semanticsearch.v1.SemanticSearchService/GetDocumentIngestionStatus` | 200 |
| POST | `/api/v3/s12.documents.v1.DocumentsService/GetNodeChildren` | 200 |
| POST | `/api/v3/s12.announcements.v1.HeadsUpService/GetIncompleteHeadsUpsCount` | 200 |
| POST | `/api/v3/s12.announcements.v1.HeadsUpService/ListHeadsUps` | 200 |
| POST | `/api/v3/s12.media.v1.PublicMediaService/GetDownloadSignedURL` | 200 |
| GET | `/api/v3/training/hippo/api/users/sync` | 200 |
| GET | `/api/v3/training/hippo/api/home-screen/for-you/widgets` | 200 |
| POST | `/api/v3/s12.inductions.player.v1.InductionsPlayerService/ListInductionProgresses` | 200 |
| GET | `/api/v3/training/hippo/api/v2/leaderBoard/instance/getAll` | 200 |
| GET | `/api/v3/training/hippo/api/banners/sync` | 200 |
| POST | `/api/v3/s12.assets.v1.OnboardingService/GetOnboardingStatus` | 200 |
| POST | `/api/v3/s12.marketplace_store.pub.v1.MarketplaceStoreService/GetCart` | 200 |
| POST | `/api/v3/s12.marketplace_store.pub.v1.MarketplaceStoreService/GetCustomer` | 200 |
| POST | `/api/v3/s12.marketplace_store.pub.v1.MarketplaceStoreService/ListCategories` | 200 |
| POST | `/api/v3/s12.marketplace_store.pub.v1.MarketplaceStoreService/ListProducts` | 200 |
| POST | `/api/v3/s12.marketplace_store.pub.v1.MarketplaceStoreService/GetProduct` | 200 |
| POST | `/api/v3/s12.contentlibrary.v1.ContentLibraryService/GetPublishPermissions` | 200 |
| POST | `/api/v3/s12.contentlibrary.v1.PublicContentLibraryService/ListCategoriesPublic` | 200 |
| POST | `/api/v3/s12.accounts.user.v1.UserService/GetCustomerProfile` | 200 |
| POST | `/api/v3/s12.subscriptions.v1.SubscriptionsService/GetModuleSubscription` | 200 |
| POST | `/api/v3/s12.structures.v1.StructuresService/SearchStructures` | 200 |
| POST | `/api/v3/s12.access.v2.structures.StructureAccessService/ListPermissions` | 200 |
| POST | `/api/v3/s12.analytics.v1.AnalyticsBuilderService/ListAnalyticsFolders` | 200 |
| POST | `/api/v3/s12.analytics.v1.AnalyticsBuilderService/ListReports` | 200 |
| POST | `/api/v3/s12.analytics.v1.AnalyticsBuilderService/GetReport` | 200 |
| POST | `/api/v3/s12.analytics.v1.AnalyticsBuilderService/GetTile` | 200 |
| POST | `/api/v3/s12.integrations.partnerfleet.v1.PartnerFleetService/GetPartnerFleetData` | 200 |
| POST | `/api/v3/s12.accounts.organisation.v1.OrganisationService/GetUser` | 200 |
| POST | `/api/v3/s12.permissions.v1.PermissionsService/GetAssignedPermissionSets` | 200 |
| POST | `/api/v3/s12.identity.admin.v1.IdentityManagementService/CanUpdatePassword` | 200 |
| POST | `/api/v3/s12.users.userfield.v1.UserFieldService/ListFields` | 200 |
| POST | `/api/v3/s12.identity.admin.v1.IdentityManagementService/CanUpdateEmail` | 200 |
| POST | `/api/v3/s12.notifications.v1.PreferencesService/GetPreferences` | 200 |
| POST | `/api/v3/s12.accounts.organisation.v1.OrganisationService/GetUserDeviceAllowance` | 200 |
| POST | `/api/v3/s12.accounts.organisation.v1.OrganisationService/GetUserDevices` | 200 |
| POST | `/api/v3/s12.contractors.v1.ContractorsService/ListUserCompanies` | 200 |
| POST | `/api/v3/s12.userdocuments.v1.UserDocumentsService/GetSettings` | 200 |
| POST | `/api/v3/s12.groups.v1.GroupsService/GetGroupsForUser` | 200 |
| POST | `/api/v3/s12.directory.v1.Directory/GetFoldersByUsers` | 200 |
| POST | `/api/v3/s12.attendance.v1.AttendanceService/ListHistoricAttendance` | 200 |
| POST | `/api/v3/s12.userdocuments.v1.DocumentTypesService/ListDocumentTypes` | 200 |
| POST | `/api/v3/s12.userdocuments.v1.UserDocumentsService/GetDocuments` | 200 |

## Appendix B — Hippo training route constants from the learner bundle

- `SOCIAL_LEARNING api/sociallearning`
- `INTERACTIONS api/Interactions`
- `PEER_AUTHORING api/peerAuthoring`
- `BANNERS api/banners/sync`
- `COLLECTIONS api/course-collections/sync`
- `COURSE api/courses/.concat(e/sync)`
- `COURSE_LESSONS api/course/.concat(e/lessons?versionType=).concat(l.ap.Published)`
- `COURSE_PROGRESS api/courseprogress/sync`
- `COURSE_CERTIFICATE api/user-course-certificates/.concat(e/).concat(t/details)`
- `LEADERBOARD api/v2/leaderBoard/instance/{e}`
- `LEADERBOARDS_V2 api/v2/leaderBoard/instance/getAll`
- `LESSON api/lessons/sync`
- `LESSON_PROGRESS api/lesson-progress`
- `LESSON_ATTEMPT_PROGRESS api/lesson-progress/.concat(e/attempt)`
- `LESSON_ATTEMPT_PROGRESS_LIST api/lesson-progress/attempts`
- `LESSONS_ACCESS api/lessons/access`
- `GAME api/game`
- `SLIDE_PROGRESS api/slide-progress`
- `STARS api/stars`
- `USER_SYNC api/users/sync`
- `USER_PERFORMANCE api/user-progress/current`
- `LESSON_NOTIFICATIONS api/lesson-progress/notifications`
- `BRAIN_BOOST_SESSION api/brainboost/sessions`
- `BRAIN_BOOST_SLIDES api/brainboost/session-slides`
- `PLAYLISTS api/playlists/sync`
- `PLAYLIST_ITEM api/playlists/.concat(e/sync)`
- `PLAYLIST_PROGRESSES api/playlists/progress/sync`
- `DISCUSSION_PROGRESS api/discussions/.concat(e/progress)`
- `DISCUSSION_ITEM api/discussions/{e}`
- `DISCUSSION_POSTS api/discussions/.concat(e/posts)`
- `APP_DISCUSSION_POSTS api/app/discussions/.concat(e/posts)`
- `DISCUSSIONS_POST_SUBSCRIPTIONS api/discussions/post-subscriptions/{e}`
- `DISCUSSION_POST_ITEM api/discussions/.concat(e/posts/){t}`
- `APP_DISCUSSION_POST_ITEM api/app/discussions/.concat(e/posts/){t}`
- `DISCUSSION_POSTS_COMMENTS api/discussions/.concat(e/posts/comments)`
- `DISCUSSION_POST_COMMENTS api/discussions/.concat(e/posts/).concat(t/comments)`
- `ASSESSMENT_ITEM api/assessments/{e}`
- `ASSESSMENT_POSTS api/assessments/.concat(e/posts)`
- `APP_ASSESSMENT_POSTS api/app/assessments/.concat(e/posts)`
- `ASSESSMENT_POST_SUBSCRIPTIONS api/assessments/post-subscriptions/{e}`
- `ASSESSMENT_POST_ITEM api/assessments/.concat(e/posts/){t}`
- `APP_ASSESSMENT_POST_ITEM api/app/assessments/.concat(e/posts/){t}`
- `ASSESSMENT_POST_COMMENTS api/assessments/.concat(e/posts/).concat(t/comments)`
- `ASSESSMENT_PROGRESS api/assessments/.concat(e/progress)`
- `ASSESSMENT_POST_FEEDBACK api/assessments/.concat(e/posts/).concat(t/comments/grade)`
- `CONFERENCE api/conferences/{e}`
- `UPCOMING_CONFERENCES api/conferences/upcoming`
- `RAPID_REFRESH_LIST api/rapid-refresh/sessions`
- `RAPID_REFRESH_ITEM api/rapid-refresh/.concat(e/sessions/){t}`
- `RAPID_REFRESH_LEADERBOARD api/rapid-refresh/.concat(e/leaderboard)`
- `SEARCH_CATALOG api/search/catalog`
- `CUSTOM_ACHIEVEMENTS api/custom-achievements/sync`
- `OBSERVATION_ITEM api/observations/.concat(e/results)`
- `OBSERVATION_RESULTS api/observations/results`
- `LEARNERS_AWARDED_CERTIFICATES api/user-course-certificates`
- `LEARNERS_AWARDED_CERTIFICATE_DOWNLOAD_URL api/user-course-certificates/.concat(e/download-link)`
- `HOME_SCREEN_UP_NEXT_CRITERIA api/home-screen/for-you/up-next/criteria`
- `HOME_SCREEN_FOR_YOU_WIDGETS api/home-screen/for-you/widgets`
- `GROUP_TRAINING_SESSION api/group-training/sessions/.concat(e/attendees)`
- `BRIEFCASE_DOCUMENT_DOWNLOAD_URL api/briefcase-document/.concat(e/download-link)`
- `DOCUMENT_DOWNLOAD_URL api/v3/media/v1/download/{e}`
