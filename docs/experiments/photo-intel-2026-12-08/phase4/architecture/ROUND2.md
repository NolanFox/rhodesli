# ARCHIVE-CONTRACT-001 second review

**PROPOSAL pending owner approval.** This branch is for review only.

## Decisions

- Resolve archive ownership before dereferencing a record, choosing a page or generating a link. Check submitted and implicit handler inputs. Reject ambiguous media names, unknown ownership and cross-archive redirects. Public media needs explicit admission through `RHODESLI_PUBLIC_MEDIA`.
- Recheck scope generation at publication. Serialize local invalidation with guarded changes. Expire membership snapshots by community. Fetch ordered pages and reject a repeating page. JSON fallback requires a deliberate local configuration with no database hints.
- Qualify new draft creators with the archive context. Existing orphan drafts lack that evidence. Preserve the narrow tested administrator exception. Review compatibility with downstream consumers before any rollout.
- Keep a minimal public liveness response. Aggregate diagnostics require the sync bearer outside archive prefixes. Count checks in the two production sync scripts still need authenticated requests to a trusted origin.
- Restore 21 of the original 203 disabled method and path pairs. The ledger in `tests/acceptance` lists positive and boundary tests for each. The remaining 182 pairs stay disabled. Public tools display existing evidence. Matching, uploads and name suggestions remain unavailable. Contributions enter review only.

## Local evidence

The first implementation passed all 219 frozen checks yet failed 34 of 63 independent probes. The original inventory check assumed an unchanged count of disabled routes. After restorations the revised check verifies the ledger against the entire original set. The original count alone would still fail. See `tests/acceptance/README.md` to run the revised checks.

The expanded local run passed 520 checks including both sets, navigation, ownership, cache and community controls. The fast app run passed 5,162 with five pre-existing upload failures, 17 skipped and one expected failure. The ML run passed 784 with two skipped. The offline full app run stopped at the Chromium photo modal after six passes.

The local lock does not provide a cross-process database transaction. Deployment, real database isolation, live media controls and production compatibility remain unverified. Review the disabled functions, allowlist and draft representation before deciding whether to adopt this proposal.
