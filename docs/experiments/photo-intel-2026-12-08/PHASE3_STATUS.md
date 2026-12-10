# Photo-intel phase 3: checkpoint before the weekly reset (2026-12-08, 23:00-01:00 ET)

Review branch only. Nothing merged, deployed or woken; no paid API, extra usage or reset redemption.
Production stays on `7c466f1`.

**Successor (2026-12-10):** [`phase4/CLOSEOUT_DEC10.md`](phase4/CLOSEOUT_DEC10.md) has the archive authorization contract, the independent route matrix, the volume reliability analysis and the partial phase-4 research.

## 1. Candidate state

| Commit | What | Independent verification |
|---|---|---|
| `ebfce0b0` | P1 alias collision on grid and timeline, date provenance, positive and negative timestamp check, model-role gate, claims corrections | Codex `gpt-6.2-sol` high: REJECT (every item PARTLY); findings in `AUDIT_PHASE2.md` section 4 |
| `e19b8ad1` | Timeline person filter and life events scoped per archive; lazy fragment builds the same decades | Included in the next check |
| `c2309fc9` | Repairs for every `ebfce0b0` finding except the Postgres date round trip | REJECT (two regressions it introduced, a cache race, more surface); `AUDIT_PHASE2.md` section 5 |
| `e1fae4e1` | Race deny, scoped navigation and event list, admin event setup path, more date formats, role position, fail-closed launcher | REJECT (edge cases and new defects); section 6 |
| `fb4d0b79` | Failed-build discard, one event ownership rule, strict ranges and clock formats, column-0 role line | REJECT (narrower edge cases, one date regression, Fox event-creation link); section 7 |
| `1258c936` | Final bounded round (`AUDIT_PHASE2.md` section 7) | REJECT: resolved the cache retry race, Fox event creation, launcher, ranges and training precision; three regressions from that round plus new surfaces (section 4) |
| next commit | Fixes the three regressions only (`2010's` and `between 1999 and 2001` dates, `151640s`, carriage-return role bypass); old-bad/new-good tests | Not independently re-verified; the verification loop was stopped here deliberately (section 4) |

Old-bad/new-good evidence for each repair is in `AUDIT_PHASE2.md` section 4: the new tests run against the
previous commit's code fail, and pass on the candidate, with each archive's own photo as a control.
Fast suite on `c2309fc9`: 4,745 passed, 5 failed. The 5 are the upload-page tests that also fail at
`bbcb9ff8` (base-revision run), so they predate this campaign.

## 2. Research results (phase-3 lead)

Full results, frozen protocol (SHA-256 `0d2fc08c...`, frozen 19:51 before any sampling), literature and
worker ledger: `phase3/`. The lead was stopped twice by the shared usage cap (20:05, and by the
coordinator's guard at 23:19), so several lanes are underpowered; every number carries its denominator.

| Experiment | Measured result | Verdict under the frozen protocol |
|---|---|---|
| E1 face-detection recall, blind double box annotation (47 photos, 5 strata incl. all 7 zero-stored-face files) | Annotator agreement F1 0.865 (0.972 without one 160-person stage group). Stored archive boxes: primary-face recall 175/261 = 67% pooled, **81% weighted [62, 100]**; without the stage group 142/144. A 2x2 tiled pass: 97% pooled, 99% weighted [98, 100]. Faces 48-96 px wide: 47% found. Zero-stored-face files hold 5 real faces in 5 of 7 files, none in the stored set. YuNet at its demo threshold 0.9 finds about 40% | First true recall measurement for this archive. Large group photos and mid-size faces are the gap; tiling is the candidate fix, but its gain (+16 pp, CI [0, +33]) rests on one photo |
| Detector score calibration | At threshold 0.9 the production detector keeps 2 of 86 faces | Any rule reading `det_score >= 0.9` as "confident" is wrong |
| E2a quality metrics vs blind legibility ratings (86 faces, 2 raters, rho 0.89) | Laplacian variance on a size-normalized crop rho +0.67 [0.46, 0.81]; stored `quality` scalar -0.17 [-0.40, 0.16]; native-resolution sharpness -0.10 | Best candidate inconclusive (underpowered); stored quality scalar and native sharpness rejected as legibility measures |
| E2b phase-2 colour flag vs 2 blind raters (120 photos, kappa 1.00) | Precision 98%; about 1 in 7.5 photos flagged monochrome is colour; weighted recall 65% | Inconclusive as a filter: "colour" is reliable, "monochrome" is not |
| E3 CORAL reproduction (1,110 files) | Matches phase 2 (mean difference +0.02 years) | Reproduced |
| E3b colour shortcut (67 rater-confirmed colour photos) | Grayscale moves CORAL's estimate 4.8 years earlier [2.7, 6.8]; sepia 7.5 | Partial: real effect, just under the pre-registered 5-year bar |
| E3a blind documentary dating | 8 photos double-read; 0 agreed documentary years; 3 single-reader years | Not testable tonight; only 4 of 22 read photos carry a year that dates the photograph |
| E3c studio active years | Gus Studio, 156 Rivington St: 1925-1946 (NYPL Photographers' Identities Catalog); 4 of 5 studios not bounded from free online sources | Fails its 3-of-5 criterion; one usable bound |

No identity matching, recognition model, label change or paid call in any lane (independently confirmed
for the first run; the resumed run used the same tools and allowlist).

## 3. Model and role evidence (summary; raw traces stay outside the repository)

- Research lead: one headless Claude Code session on `claude-fable-5-2`, started 19:43, stopped by the shared
  five-hour cap at 20:05 (HTTP 429), resumed as the same session at 22:55 with its frozen protocol and saved
  outputs. Every parent response reports `claude-fable-5-2`, standard tier and speed, Fast off, no API key.
  Effort "high" is a launch setting; the responses do not expose an effective effort value.
- Delegation: workers served by `claude-opus-5-5` (vision annotators, readers), `claude-sonnet-5-5` (second
  annotators, literature, studios) and `claude-haiku-5-5` (one fetch), read from each worker's own response
  events. In the first run 19 dispatches completed, 20 failed when the cap hit and 6 were rejected by the
  provider's concurrency limit.
- Independent trace review (Codex, read-only): PARTLY SUPPORTED. Confirmed the model, the protocol freeze
  before sampling, real delegation used by the lead, annotator blindness, and no identity matching or paid
  call. Flagged one worker's two writes to a mistyped path outside the workspace (copied in by the lead)
  and the unverifiable effort value.
- Project gate: `.claude/rules/model-role-gate.md`, a SessionStart reminder that runs the receipt validator's
  self-test, and a PreToolUse Agent/Task hook that blocks a dispatch without an exact `ROLE:` line and blocks
  when the check itself cannot run. Runtime-verified in a disposable copy (near-miss role blocked, exact role
  allowed).

## 4. Remaining blockers before any release decision

Release stays on hold. Five rounds of scoped independent verification (Codex `gpt-6.2-sol` high,
read-only) each returned REJECT. Every round confirmed real repairs and found real defects, several of
them introduced by the previous round's repairs, and the findings moved to narrower edge cases and new
surfaces. The loop was stopped before the weekly boundary rather than run as an open-ended tournament.
Complete list of what the last verification left open:

| Item | Kind |
|---|---|
| PHOTO-API-SCOPE-001: read-only `/api/photo/...` GET endpoints are not archive-scoped | Release blocker (verifier) |
| IDENTITY-SCOPE-COLLISION-001: identity membership comes from alias-expanded photo IDs, so an identity seen only in an ambiguous duplicate counts in both archives | Release blocker (verifier) |
| DATE-META-POSTGRES-001: Postgres mode stores no date provenance or EXIF fields | Blocks claiming production date persistence; schema decision needed |
| Admin Speed Loop can start from another archive's photo and land on a 404 (`person_routes.py` gallery launch target) | Defect, new surface |
| Event list and identity filter cap `life_events` before archive filtering, so a valid own event can be cut off; single-event link reads not paginated | Defect |
| Admin events list and detail disagree when a read has no row count (list shows "unassigned", detail 404) | Defect |
| Authorization uses one per-request snapshot, so a cache invalidation racing a request can use the previous generation | Residual race |
| Four tests need a writable temp directory and could not run in the verifier's sandbox (they pass locally) | Verification limit |

The rendered browser timestamp check passes on the candidate (receipt below); the verifier asks that the release candidate itself also exercise the refreshed AI
markup before any release.

Rendered check receipt: local JSON mode, iPhone 13 and 1440x900, a photo with a known 2013 scan
timestamp. Positive (timestamp labelled as a file timestamp) and negative (no capture-date field and no
"Date:" row shows 2013) pass on the candidate; the same check fails both halves on `bbcb9ff8`.

## 5. Inputs for the strategic review (not decisions)

- Highest-value release candidate, once accepted: archive isolation (the two production exposures above), the
  documented/estimated/unknown date handling, and no scan dates shown as photo dates. These are small,
  testable and visitor-relevant.
- Research worth keeping: blind double-annotated detection recall gives the first real recall measurement for
  this archive (section 2); it also shows which detector settings must not be used.
- Not recommended next: another platform rewrite, more recognition work, or new report rounds.
- Open choice for the owner: pause new Rhodesli development after this checkpoint and review it on the
  credential-free local environment, versus a narrow safety release once the candidate is accepted and you
  approve it.

*AI-generated summary, Claude Opus 5.5 (coordinator), 2026-12-08.*
