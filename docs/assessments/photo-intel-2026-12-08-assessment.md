# Assessment: photo-intel campaign, 2026-12-08

Scope: owner-requested 4-hour R&D campaign on historical photo recognition and contextual evidence.
Branch `research/photo-intel-2026-12-08` (worktree `~/rhodesli-worktrees/photo-intel-2026-12-08`),
based on `origin/main` 7c466f18. Offline only: no deploy, no service woken, no paid call, no data,
identity or annotation changed. Started 13:29 ET.

## Models and resources (actual, from transcripts)

| Role | Model | Calls | Output tokens | Cache-read input |
|---|---|---|---|---|
| Coordinator / integrator | Opus 5.5 (`claude-opus-5-5`), standard mode | 181 | 214k | 59.6M |
| Research specialist | Fable 5.1, effort high (requested 5.2; runtime alias resolved to 5.1) | 12 | 34k | 1.7M |
| Independent acceptance | Codex `gpt-6.2-sol`, effort high, read-only sandbox, service tier default | 1 run | see AUDIT.md | |

Weekly allowance percentage was not observable from inside the session. CPU work: about 75
minutes of wall-clock compute on an Intel i9 (crop cache, AdaFace embedding, degradation, no-bridge).

## Phase verdicts

| Phase | Verdict | Evidence |
|---|---|---|
| 1 Context recovery | Done | INVENTORY.md: stack correction (ArcFace R50, not AdaFace), four causes of 0/470 |
| 2 Fable research | Done, as 5.1 | FABLE_RESEARCH.md, 33 citations; caught my RetinaFace-vs-SCRFD error |
| 3 Honest baseline | Done | AD-253 protocol; age-gap holdout is the new instrument |
| 4 Experiments | Done, mostly negative | 6 conditions + degradation + no-bridge; nothing adopted into production scoring |
| 5 Contextual evidence | Done (offline) | chronology.py, 50/50 injection recall, 18 review flags + 9 self-contradictory birth records |
| 6 UX diagnostic | Done, bounded | 5 root causes; local env cannot show data-dependent flows (U1) |
| 7 Acceptance | REJECT, then one targeted repair | AUDIT.md: 6 FAIL fixed; holdout leak corrected (>=20y 89.4% to 84.6%) |
| 8-9 Commits, AD, skills, log | Done | AD-253/254/255, ml-pipeline + ux-review skills, fox-ai work log |

## Metanalysis

What worked: building the measurement before the model. The benchmark fix alone explained the
March result, and the age-gap holdout turned "99% solved" into a visible 61.9% problem (>=30y) with a
single dominant failure (father/son at matched ages). Calibrating the exposure grouping on Dot's two
non-biometric duplicate pairs gave a known-answer check instead of a guessed threshold. Stratifying
by identity shrank the pooled k-reciprocal gain to an inconclusive +2-3 pt. The independent audit
then caught a real leak in my first holdout (per-face withholding let mis-dated copies of near-age
sittings through), which had overstated >=20y accuracy by 4.8 pt.

What missed: (1) my Fable brief called the detector RetinaFace; it is SCRFD. (2) I spent ~3 minutes on
InsightFace genderage before checking its distribution; a 30-second percentile check first would
have shown it useless. (3) The local UX run could not test data-dependent flows; checking
`/c/rhodes/people` for a non-zero count before writing the crawler would have scoped U1 earlier.
(4) Fable 5.2 was not reachable through the subagent alias; the repo's pinned-runner route exists
but the owner asked for the subagent mechanism, so the limitation is reported, not worked around.

Creative independence kept: refusing to ship k-reciprocal or AdaFace on CI-overlapping gains, and
treating the banded-suggestion change as an owner decision rather than wiring it in.

Not done: generation-aware context prior (data linkage missing), quality-routed small-face
challenger, KP-RPE challenger, detector recall probe, any production-surface verification.

## Phase 2 (17:13-ET start, same day): research, local environment, visitor features

**Delivered:** credential-free local environment on the production code path; archive-scoped
collections and timeline (fail closed, registry-ID authorization); batched collection grids;
variant-aware People search; capture-date provenance; chronology repairs; historical findings for 50
photos in 29 cases; nine birth records analysed against the tree with discriminating records named;
document ledger (11 exact date agreements between archive documents and the tree); detection,
color-dating and OCR experiments; Fable 5.2 synthesis (verified `claude-fable-5-2`); AD-256.

**What went well:** parallel lanes ran on cheaper models while the coordinator kept the code moving;
every worker result was checked before it shaped a claim; two of my own claims were overturned by
follow-up evidence and corrected (the scan-date bug did not reach production; the large-face "miss"
was duplicate stored entries).

**What went badly:** the first submission leaked across archives through a bare API path and a
fail-open guard, and used filename-hash aliases for authorization: Codex rejected it (4 P1). My
casebook truncation dropped two of nine birth records from Fable's input. My own test helper leaked a
patched `Path.read_text` into other tests for a while. I read part of the transcription gold set after
seeing Gemini's text, which biases the OCR comparison toward Gemini.

**Lessons:** scope helpers must resolve the community themselves rather than trust middleware state;
authorize by durable IDs only; count items per section after truncating any casebook; stop stacked
patches in reverse order; read transcription gold blind to model output.
