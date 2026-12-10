# Archive authorization contract (v1, 2026-12-10)

Base: branch research/photo-intel-2026-12-08 @ 6970d0f7. One module owns every archive decision:
`app/archive_scope.py`. Routes never decide archive membership themselves.

## 1. Why the defects kept recurring (root causes)

1. No single decision point. Each route calls a different helper (or none); `/api/...` GET handlers have
   no check at all because CommunityMiddleware skips bare `/api/` paths and nothing else is in front of them.
2. Two membership notions for the same thing: raw registry IDs (authorization) and alias-expanded IDs
   (`_get_community_photo_ids`), and identity membership is derived from the alias-expanded one.
3. Reads are capped (PostgREST default page) or unpaginated BEFORE archive filtering, and each caller
   picks its own completeness rule, so list and detail disagree.
4. Authorization state is read from module globals at different moments inside one request.

## 2. Objects and the one function that decides each

A request resolves ONE `ArchiveScope` (cached on `request.state`): `archive_scope.scope_for(request)`.

| Object | Decided by (only place) | Rule |
|---|---|---|
| Archive of a request | `scope_for(request)` | `/c/<slug>/...` = that archive (also `/c/<slug>/api/...`). Root URLs and bare `/api/...` = the default archive. Unknown slug = 404 (middleware). |
| Photo (any ID form: cache ID, registry ID, inbox ID) | `scope.photo(photo_id)` | Visible only if EVERY registry row behind the displayed cache entry belongs to the archive (raw registry membership, never alias-expanded). Ambiguous duplicate registration = visible in neither archive. |
| Face | `scope.face(face_id)` | Visible iff its photo is. Face with no known photo = deny. |
| Identity / person | `scope.identity(identity_id)` and `scope.identity_ids()` | Member iff it has at least one face in a photo that `scope.photo` allows (after following `merged_into`). Membership is derived from AUTHORIZED photos, so an identity seen only in an ambiguous duplicate is a member of neither archive. |
| Event | `scope.event(event_id, admin)` / `scope.filter_events(events, admin)` | Owned iff a participant is in `identity_ids()` or a linked photo passes `scope.photo`. Link tables are read completely (paginated, ordered, count-checked). The admin "unassigned" path (no participants, no photos) requires count-confirmed complete reads; list and detail call the same function. |
| Collection | derived: a collection is listed/counted only through photos that pass `scope.photo` | |

Modes: `open` (no database configured: credential-free local JSON mode; everything allowed, as today),
`scoped`, `deny` (a configured database could not produce the scope, the alias map is untrusted, a cache
build is in progress, or the registry is unavailable: EVERYTHING denied). Unknown always means deny;
unknown and foreign objects give the same 404 (no existence oracle).

Existing helpers (`photo_visibility_predicate`, `photo_visible_to_request`, `_event_identity_scope`,
`filter_events_for_request`, `_get_community_identity_ids`) stay as thin delegates so old call sites and
tests keep working, but contain no rules of their own. `_get_community_photo_ids` (alias-expanded) is
no longer used for any authorization or membership decision.

## 3. How every route reaches it

1. Central gate, registered once (`app.before`), runs before every handler for GET/HEAD. It reads the
   matched route's path parameters: `photo_id` -> photo, `face_id` -> face, `identity_id`/`person_id`/
   `person_a`/`person_b` -> identity, `event_id` -> event. Deny = 404 before the handler runs. A new by-ID
   route is therefore scoped by construction; an exemption must be listed by path with a reason in
   `GATE_EXEMPT`.
   - Preserved behaviour: an admin opening an unprefixed `/person/<id>` whose person lives only in another
     archive is redirected to that archive's URL (FB-063); visitors get 404.
2. List/search/aggregate routes filter through the same `ArchiveScope` (`scope.photo`, `scope.identity_ids()`,
   `scope.filter_events`).
3. Route policy table (`app/archive_route_policy.py`): every live GET route is classified
   `GATED` (by-ID, central gate) | `SCOPED_LIST` | `ADMIN` (role-gated tool, cross-archive by design, listed
   with reason) | `TOKEN` | `PUBLIC_NO_ARCHIVE_DATA` | `NOT_CHECKED` (honest gap). A structural test fails
   when a live GET route is missing from the table, so a new route cannot ship unclassified.
4. Writes (POST/PUT/DELETE) are role-gated (`_check_admin`) and are outside this contract; stated, not solved.
5. Public image/crop file URLs are public-by-link by design (ASSET-ACCESS-POLICY-001); outside this contract.

## 4. Consistency under cache invalidation (the race)

`ArchiveScope` captures one snapshot (membership, alias map, cache keys, face map) and the scope
generation. Every invalidation or rebuild bumps the generation. A registered `after` hook discards any
scoped GET response whose generation changed during the request (503 + Retry-After), so no response is
ever assembled from two generations. Fail closed, one place.

## 5. Negative-control matrix (each negative has a same-archive positive control)

Fixture: archive A (default, slug rhodes) and B. Photos `a_only`, `b_only`; shared file registered as
`inbox_shared` in A and `hash_shared` in B (ambiguous). Identities: `ident-a` (face in `a_only`),
`ident-b` (face in `b_only`), `ident-dup` (faces only in the shared file).

| # | Request | Must | Control |
|---|---|---|---|
| P1 | `GET /api/photo/b_only` (bare = A) | 404, no B data | `GET /api/photo/a_only` 200; `GET /c/<B>/api/photo/b_only` 200 |
| P2 | `/api/photo/b_only/ai-sections`, `/media-group`, `/api/face-alignment/b_only` bare and under `/c/<A>/` | 404 / no B data | same paths for `a_only` succeed |
| P3 | all P1-P2 paths for `inbox_shared` and `hash_shared` in A and B | 404 in both | `a_only` in A, `b_only` in B |
| P4 | P1 with registry unavailable; with alias build flag; with build in progress | 404 for every photo incl. own | restore -> own photo 200 |
| I1 | `ident-dup` in `_get_community_identity_ids(A)` / `(B)` | in neither | `ident-a` in A only, `ident-b` in B only |
| I2 | `/c/<A>/person/ident-b`, `/api/person/ident-b/gallery`, `/person/ident-b/photos`, `/identify/ident-b` | 404 | `ident-a` in A 200 |
| I3 | person in both archives: gallery under A | lists no B photo | lists the A photo |
| S1 | admin person page under A for a person whose first unresolved photo is B's | Speed Loop link targets an A photo (or is absent), never a B photo | link present when an A photo has unresolved faces |
| E1 | `/events` with the archive's own event at position > 1000 in `life_events` (fake enforces a 1000-row server cap and returns exact counts) | own event listed | foreign event not listed |
| E2 | `/events?identity_id=<own>` with the own event beyond the cap | listed | |
| E3 | event detail whose participants/photos exceed one server page | all own links considered | |
| E4 | admin, link reads return no row count | list and detail agree (both hide the unassigned event) | with counts: both show it |
| R1 | generation bumped between scope creation and response | response discarded (503), no body from mixed generations | no bump -> 200 |
| G1 | structural: every live GET route appears in the policy table; every GATED route has a gated path param; `/api/` bare routes with `photo_id` are GATED | | |
