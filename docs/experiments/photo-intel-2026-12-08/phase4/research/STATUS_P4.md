# Phase-4 research status (2026-12-10): PARTIAL, no new result

Lead: the same Fable 5.2 research session as phase 3 (`d4062116`), resumed 13:38 ET with its phase-3
protocol frozen. The shared Claude five-hour cap stopped it at 13:48. Per the owner's later decision it was not
restarted. Nothing below is a finished measurement.

## Done

| Item | State | Evidence |
|---|---|---|
| Phase-4 protocol (`PROTOCOL_P4.md`) | **Frozen before sampling** at 13:42, SHA-256 `47b65975...` (`PROTOCOL_P4_FREEZE.txt`). Phase-3 `PROTOCOL.md` unchanged (`0d2fc08c...`) | Freeze record states no held-out image had been viewed, annotated, rated or read |
| Held-out crowded/small-face sample (P4-a) | **Drawn**: domain H = 125 files (strata HE 8, HM 18, H0 99); sample 32 (HE 8 census, HM 9, H0 15) plus 9 reserves, seeded per protocol | Lead-only files, kept outside Git |
| Detector and tile outputs for the sample | Computed (stored boxes, 2x2 and 3x3 tiled passes) | Not compared with ground truth yet |
| Phase-3 vision triage (interrupted at 301 of 1,110) | **Completed**: 1,110 of 1,112 files. 242 show any text; 88 flagged as carrying date evidence. Against the 22 phase-3 blind readings: flagged 5 of the 7 photos where a reader found date evidence, and 0 of the 15 where none was found | Triage by the lead; not independently checked |
| Lead adjudication of phase-3 E1 box disagreements | 62 disputed boxes classified (for example hard face, artwork, not a face); 4 false-positive checks | Lead-only; not yet merged into RESULTS.md |

## Partial (do not cite as results)

- Blind box annotation of the held-out sample: annotator A (Opus 5.5) finished 8 of 32 photos, annotator
  B (Sonnet 5.5) 6 of 32; only 3 photos have both. P4-a (is tiling a real fix?) has **no answer yet**.
- E2a quality and E2b/E3b colour result files were rewritten at 13:46-13:48 during the denominator
  reconciliation. They were not diffed against phase-3 `RESULTS.md`, which was not updated. Treat phase-3
  `RESULTS.md` as the current reported numbers: NOT CHECKED.
- P4-b (zero-detection), P4-c (quality with more faces), P4-d (documentary dates): not started beyond
  pool definitions.

## Model attribution (from the session's response events)

Lead parent turns: `claude-fable-5-2`, service tier and speed standard, no API key; configured effort high,
effective effort not exposed. Four Fable-directed dispatches (blind box checker, annotator A twice, annotator B)
served by `claude-opus-5-5` and `claude-sonnet-5-5`. Whether the lead adopted their outputs is
**not verified**: the session ended before it recorded decisions.

## Kept outside Git

Annotations, crops, image sheets, per-file detector output and the ID map stay in the coordinator's scratch
workspace: they name archive files, some with personal names. Only aggregates go here.

## Resume (only on the owner's go-ahead)

Same session: `cd <scratch>/p3/lead && claude -p --resume d4062116-e269-4523-8e24-2ef6af21d855
--model claude-fable-5-2 --effort high`. Next step: finish double annotation of the 32 held-out
photos, then run the frozen P4-a analysis. Do not redraw the sample.

*AI-generated status, Claude Opus 5.5 (coordinator), 2026-12-10.*
