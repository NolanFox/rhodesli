"""Archive route proposal pending owner. Exact registrations only, GET includes HEAD.

DENY leaves tools without a verifiable owner unavailable in multi-archive mode.
Single-corpus JSON development has no archive boundary. Media still needs publication.
"""

POLICY = {}


def _allow(category, verbs, *paths):
    for path in paths:
        for verb in verbs.split():
            POLICY[verb, path] = category


_allow("MEDIA", "MOUNT", "/static")
_allow("MEDIA", "GET POST", "/{fname:path}.{ext:static}")
_allow("MEDIA", "GET", "/photos/{filename:path}", "/photo/{photo_id}/download")
_allow(
    "PUBLIC_NO_ARCHIVE_DATA",
    "GET POST",
    "/health",
    "/robots.txt",
    "/favicon.ico",
    "/login",
    "/signup",
    "/forgot-password",
    "/reset-password",
)
_allow("PUBLIC_NO_ARCHIVE_DATA", "GET", "/logout", "/auth/callback")
_allow("PUBLIC_NO_ARCHIVE_DATA", "POST", "/auth/session", "/auth/exchange-code", "/login/modal")
# Synchronization is a platform operation, only with the original token and no archive prefix.
_allow(
    "TOKEN",
    "GET",
    "/api/sync/photo-index",
    "/api/sync/status",
    "/api/sync/identities",
    "/api/sync/annotations",
    "/api/sync/embeddings",
    "/api/sync/staged",
    "/api/sync/staged/download/{filepath:path}",
)
_allow(
    "SCOPED_LIST",
    "GET",
    "/",
    "/about",
    "/help",
    "/photos",
    "/people",
    "/collections",
    "/collection/{slug}",
    "/events",
    "/timeline",
    "/api/timeline/more",
    "/api/search",
    "/api/review-search",
    "/api/face/tag-search",
)
_allow("SCOPED_LIST", "GET POST", "/api/photos/more", "/tools/search")
_allow(
    "GATED",
    "GET",
    "/photo/{photo_id}",
    "/photo/{photo_id}/partial",
    "/api/photo/{photo_id}",
    "/api/photo/{photo_id}/ai-sections",
    "/api/photo/{photo_id}/media-group",
    "/api/face-alignment/{photo_id}",
    "/person/{person_id}",
    "/person/{person_id}/photos",
    "/api/person/{person_id}/gallery",
    "/identify/{person_id}",
    "/events/{event_id}",
)
_allow(
    "GATED",
    "GET",
    *(
        "/api/identity/{identity_id}/" + suffix
        for suffix in (
            "search",
            "faces",
            "photos",
            "rejected",
            "rejected/close",
            "neighbors/close",
            "notes",
            "metadata-form",
            "metadata-display",
            "rename-form",
            "name-display",
        )
    ),
)
_allow(
    "MUTATION",
    "POST",
    "/api/photos/bulk-update-source",
    "/api/photo/{photo_id}/collection",
    "/api/photo/{photo_id}/source",
    "/api/photo/{photo_id}/source-url",
    "/api/photo/{photo_id}/metadata",
    "/api/photo/{photo_id}/correct-date",
    "/api/photo/{photo_id}/confirm-date",
    "/api/photo/{photo_id}/back-transcription",
    "/api/events",
    "/api/events/{event_id}/photos",
    "/api/events/{event_id}/participants",
    "/api/identity/{identity_id}/notes",
    "/api/identity/{identity_id}/rename",
    "/api/identity/{identity_id}/metadata",
)
_allow(
    "MUTATION",
    "DELETE",
    "/api/events/{event_id}/photos/{photo_id}",
    "/api/events/{event_id}/participants/{identity_id}",
)

# Explicit inventory of routes still awaiting a narrower ownership proof.
_allow(
    "DENY",
    "GET",
    *"""
/admin/approvals
/admin/audit
/admin/cluster-batch
/admin/cluster-review/next
/admin/communities
/admin/communities/new
/admin/communities/{slug}/edit
/admin/event-groups
/admin/export/all
/admin/export/identities
/admin/export/photo-index
/admin/gedcom
/admin/ml-dashboard
/admin/pending
/admin/proposals
/admin/review-queue
/admin/review/birth-years
/admin/rhodes-inbox
/admin/rhodes-inbox/{slug}
/admin/staging-preview/{job_id}/{filename:path}
/admin/upload-review
/api/admin/db-size
/api/admin/disk-usage
/api/admin/ml-health
/api/admin/quick-identify-form/{face_id}
/api/admin/search-person-in-collection
/api/cluster-review/enrichment-panel
/api/cluster-review/gedcom-panel
/api/cluster-review/search-identities
/api/communities/switcher
/api/compare
/api/compare/find-similar-targets
/api/compare/from-photo
/api/compare/search-person
/api/compare/search-person-photo
/api/compare/search-unified
/api/compare/status/{job_id}
/api/discoveries
/api/discoveries/photo-options
/api/find-similar/{identity_id}
/api/gedcom/search
/api/health/data
/api/identity/{identity_id}/neighbors
/api/identity/{identity_id}/skip-hints
/api/identity/{source_id}/distance/{target_id}
/api/identity/{target_id}/co-occurrence-preview/{neighbor_id}
/api/identity/{target_id}/compare/{neighbor_id}
/api/match/next-pair
/api/proposed-matches
/compare/pair
/compare/result/{result_id}
/create-archive
/discoveries
/facecompare/result/{result_id}
/identify/{person_a}/match/{person_b}
/people/{identity_id}/similar
/upload
/upload/status/{job_id}
/uploads/facecompare/{filename:path}
""".split(),
)
_allow(
    "DENY",
    "POST",
    *"""
/admin/approvals/batch-approve
/admin/approvals/{ann_id}/approve
/admin/approvals/{ann_id}/reject
/admin/approvals/{ann_id}/skip
/admin/approvals/{ann_id}/undo
/admin/communities
/admin/communities/{slug}
/admin/gedcom/apply
/admin/gedcom/cancel
/admin/gedcom/confirm/{xref}
/admin/gedcom/reject/{xref}
/admin/gedcom/skip/{xref}
/admin/gedcom/upload
/admin/pending/batch-approve
/admin/pending/{job_id}/approve
/admin/pending/{job_id}/mark-processed
/admin/pending/{job_id}/reject
/admin/rhodes-inbox/{slug}/approve
/admin/rhodes-inbox/{slug}/reject
/api/admin/analyze-event-context/{photo_id}
/api/admin/force-state/{identity_id}/{new_state}
/api/admin/ml-compare
/api/admin/ml-warm
/api/admin/recluster
/api/admin/reconcile
/api/admin/run-migrations
/api/cluster-review/batch-confirm
/api/cluster-review/confirm
/api/cluster-review/confirm-all
/api/cluster-review/dismiss
/api/cluster-review/learn-different
/api/cluster-review/learn-revert
/api/cluster-review/learn-same
/api/cluster-review/merge
/api/cluster-review/reject
/api/cluster-review/reject-all
/api/cluster-review/save-name
/api/cluster-review/skip
/api/cluster-review/undo
/api/compare/contribute
/api/compare/create-result
/api/compare/execute
/api/compare/pair/match
/api/compare/pair/upload
/api/compare/realtime
/api/compare/result/{result_id}/respond
/api/compare/upload
/api/compare/upload-multiple
/api/compare/upload/select
/api/compare/vs-person
/api/discovery/confirm
/api/discovery/reject
/api/discovery/undo
/api/estimate/retry
/api/estimate/upload
/api/face-alignment/{photo_id}
/api/face/create-identity
/api/face/quick-action
/api/face/tag
/api/face/{face_id:path}/detach
/api/facecompare/select
/api/facecompare/upload
/api/gedcom/link
/api/gedcom/unlink
/api/identify/{person_a}/match/{person_b}/respond
/api/identify/{person_id}/respond
/api/identity-suggestion/{suggestion_id}/accept
/api/identity-suggestion/{suggestion_id}/needs-more
/api/identity-suggestion/{suggestion_id}/reject
/api/identity/{identity_id}/bulk-merge
/api/identity/{identity_id}/bulk-reject
/api/identity/{identity_id}/propose-match
/api/identity/{identity_id}/reject-match/{neighbor_id}
/api/identity/{identity_id}/restore
/api/identity/{identity_id}/set-primary-face/{face_id:path}
/api/identity/{identity_id}/undo-merge
/api/identity/{id}/skip
/api/identity/{source_id}/reject/{target_id}
/api/identity/{source_id}/unreject/{target_id}
/api/identity/{target_id}/merge/{source_id}
/api/identity/{target_id}/suggest-merge/{source_id}
/api/match/decide
/api/ml-review/birth-year/accept-all-high
/api/ml-review/birth-year/{identity_id}/accept
/api/ml-review/birth-year/{identity_id}/reject
/api/notifications/create
/api/person/{person_id}/comment/{comment_id}/hide
/api/photo/{photo_id}/anchor-compare
/api/photo/{photo_id}/back-image
/api/photo/{photo_id}/reanalyze
/api/photo/{photo_id}/transform
/api/proposed-matches/{source_id}/{proposal_id}/accept
/api/proposed-matches/{source_id}/{proposal_id}/reject
/api/relationship/add
/api/relationship/remove
/api/relationship/update
/api/skipped/{identity_id}/focus-skip
/api/skipped/{identity_id}/name-and-confirm
/api/skipped/{identity_id}/reject-suggestion
/api/sync/push
/api/sync/repair-upload
/api/sync/resync-supabase
/api/sync/staged/clear
/api/sync/staged/mark-processed
/api/upload/stream
/compare
/confirm/{identity_id}
/create-archive
/estimate
/identity/{identity_id}/reset
/identity/{identity_id}/skip
/inbox/{identity_id}/confirm
/inbox/{identity_id}/reject
/inbox/{identity_id}/review
/reject/{identity_id}
/sitemap.xml
/upload
""".split(),
)

_allow(
    "SCOPED_LIST",
    "GET",
    "/tools",
    "/tools/estimate",
    "/estimate",
    "/api/estimate/photos",
    "/tools/compare",
    "/compare",
    "/facecompare",
)

GRAPH_PATHS = frozenset({"/connect", "/tree", "/map", "/api/tree/data", "/api/tree/search", "/api/tree/expand"})
_allow("SCOPED_LIST", "GET", *GRAPH_PATHS)

_allow("SCOPED_LIST", "GET", "/activity", "/api/onboarding/discover")
PENDING_PATHS = frozenset(
    [
        "/api/person/{person_id}/comment",
        "/api/annotations/submit",
        "/api/annotations/guest-submit",
        "/api/annotations/stash-and-login",
        "/api/annotations/login-and-submit",
    ]
)
_allow("MUTATION", "POST", *PENDING_PATHS)

_allow("SCOPED_LIST", "GET", "/sitemap.xml", "/notifications", "/api/notifications/count", "/my-contributions")

# Signed-in accounts can acknowledge their own archive-bound notices only.
RECEIPT_PATHS = frozenset(("/api/notifications/{notification_id}/read", "/api/notifications/mark-all-read"))
_allow("MUTATION", "POST", *RECEIPT_PATHS)
