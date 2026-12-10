# Dec 10 reset window: closeout and recovered work

Review branch `research/photo-intel-2026-12-08`; base `6970d0f7`. Production `7c466f1` untouched: nothing merged,
deployed or woken; no paid calls; extra usage off. No application code changed in this commit. It holds
documents, one candidate test kept out of the test suite, and backlog entries.

The window ran 13:36-13:48 ET before the shared Claude five-hour meter went from 1% to 100%. That
included this coordinator, two Rhodesli Fable leads and the Burd session's Fable lead. Codex (pre-cutoff,
single owner) and Gemini ran on their own quotas. The owner then switched to closeout (fox-ai plan §9): no
restart of the Fable leads and no further Codex.

## Status of each output

| Output | Status | Where |
|---|---|---|
| Archive authorization contract (Fable 5.2 architecture lead) | **COMPLETE as a design; not implemented, not independently reviewed** | `architecture/CONTRACT.md` |
| Route inventory and negative-control matrix (Codex `gpt-6.2-sol` high, read-only, 13:37-13:56) | **COMPLETE**; spot-checked by the coordinator against code (below) | `architecture/ACCEPTANCE_MATRIX_CODEX.md` |
| Live route table (280 routes, 134 GET), dumped by the architecture lead | COMPLETE | `architecture/live_routes.tsv` |
| Candidate acceptance test for photo API rows P1-P4 (worker for the architecture lead) | **PARTIAL / UNFROZEN**: not hashed, not reviewed. Renamed so pytest does not collect it | `architecture/candidate_tests/` |
| Identity, events, generation and structural acceptance tests | **NOT WRITTEN**: the other two workers failed at the usage cap | contract rows I1-I3, S1, E1-E4, R1, G1 |
| Implementation of the contract | **NOT STARTED** | next task below |
| Volume note (Sonnet 5.5 worker, read-only) | COMPLETE, with a coordinator correction on the 495.7 MB source | `reliability/VOLUME_NOTE_SONNET.md` |
| Volume write-path analysis (Gemini 4 Neon high via Antigravity, pinned runner) | **COMPLETE**: receipt PASS, read-only file tool only, production code `7c466f18`. Ranking claims are plausible, not measured | `reliability/WRITE_PATHS_GEMINI.md` |
| Research phase 4 (Fable 5.2 research lead) | **PARTIAL, no new result**: protocol frozen before sampling, sample drawn, triage completed | `research/STATUS_P4.md` |
| Real Postgres date-provenance round trip | **NOT CHECKED**: the Docker daemon is not running; the lead chose not to start it on the shared Mac | DATE-META-POSTGRES-001 |

## Claims checked against code by the coordinator

- `/person/{person_id}` (`app/person_routes.py:1887`) takes the archive slug only for links and has no
  membership check. Confirmed; new backlog item PERSON-SCOPE-001.
- `/photos/{filename:path}` (`app/main.py:1520`) serves a file by name with no archive check. Confirmed.
  Whether this is a defect depends on the open ASSET-ACCESS-POLICY-001 decision.
- `_get_community_photo_ids` unions alias-expanded IDs, and identity membership derives from it. Confirmed
  (IDENTITY-SCOPE-COLLISION-001).
- Photo API leak (PHOTO-API-SCOPE-001): the candidate test, run once on `6970d0f7`, gives 12 passed (all
  same-archive positive controls) and 80 failed. Example: under archive A, `GET /api/photo/b_only` returns
  200 with archive B's photo JSON. This is old-bad evidence only; there is no new-good run yet.
- Volume: production ingest copies uploads into `raw_photos/` on the volume (`core/ingest_inbox.py`, ~line
  815), and the startup disk cleanup in `app/main.py` (~lines 1285-1420 at `7c466f18`) never references
  `raw_photos`. Confirmed. Whether `raw_photos/` is actually what fills the volume is **unmeasured**.

## Where the designs disagree (owner decisions before implementation)

1. **Direct media URLs.** The Fable contract leaves image/crop files public-by-link and out of scope; the Codex
   matrix requires cross-archive denial for raw photo, crop mount, dotted fallback and download destinations.
   This is ASSET-ACCESS-POLICY-001.
2. **Mutations.** The contract scopes reads only (writes are admin-gated). The matrix also requires archive
   checks on POST/DELETE routes.
3. **Platform exceptions** (GEDCOM-owner shortcut, admin unassigned events, global maintenance): Codex asks for
   an explicit policy with its own tests.

## Next implementation task (precise)

ARCHIVE-CONTRACT-001 in `docs/BACKLOG.md`:
1. Settle the three decisions above.
2. An author other than the implementer finishes and freezes the acceptance tests from `CONTRACT.md` §5 and
   the Codex matrix. Start from the candidate test; run every file on `6970d0f7` first and record the failures.
3. Implement `app/archive_scope.py`, the central by-ID GET gate, the route policy table with its structural
   test, and the generation check. Keep the existing helpers as thin delegates.
4. Rerun the frozen tests and the full fast suite. The 5 upload-page tests that fail at `bbcb9ff8` are
   pre-existing.
5. Get independent review of the exact candidate.

Do not go back to route-by-route patches.

## Models and receipts

- Coordinator: Claude Code 2.1.341, Opus 5.5.
- Architecture lead: session `4569adff`, `claude -p --model claude-fable-5-2 --effort high`.
  - Parent turns: 58 responses on `claude-fable-5-2`, standard tier and speed.
  - Workers: 3 acceptance-test workers, served by `claude-sonnet-5-5` and `claude-opus-5-5`; all 3 failed at the cap.
  - Role gate: blocked three dispatches whose `ROLE:` line was not an exact role name. The lead corrected them, so the gate worked as designed.
- Research lead: `d4062116`; details in `research/STATUS_P4.md`.
- Codex: `gpt-6.2-sol` high, read-only, 303,517 tokens. A watchdog was set to kill it at 14:06, but it exited by itself at 13:56. No Codex use after that.
- Gemini: conversation `30538240`, `gemini-4-neon-high`.
  - An earlier attempt was killed by the pinned runner for calling a shell tool (UNVERIFIED, not used).
  - Gemini weekly quota went from 63.55% to 61.61% remaining.
- Raw streams and traces stay outside Git, in the coordinator's scratch workspace.

## Resume commands (only on the owner's go-ahead)

- Architecture lead: in the review worktree, run `claude -p --resume 4569adff-b4b0-4486-b10e-745aa44d341d --model claude-fable-5-2 --effort high`.
- Research lead: see `research/STATUS_P4.md`.

## Lesson

A shared Claude meter can rise more than 10 points a minute with several Fable leads and image workers running.
A guard that polls once a minute and freezes at a fixed percentage overshot: the meter went from 89% to 100%
between two reads. Future launches should budget from aggregate in-flight exposure, start fewer heavy leads,
and write artifacts before the expensive step finishes.

*AI-generated summary, Claude Opus 5.5 (coordinator), 2026-12-10.*
