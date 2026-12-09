# WORKERS: delegation ledger (phase 3 research lane) — final table

Lead: Claude Fable 5.2 (this session). Workers are subagents launched with the Agent tool.

- "Requested" is the alias passed to the tool. "Served" is the model id read from the worker's own
  transcript events (`"model":"claude-..."` on its assistant messages). Second-session workers: I
  grepped each transcript; Opus workers show only `claude-opus-5-5`, Sonnet workers show
  `claude-sonnet-5-5` on every assistant message (the one `claude-opus-5-5` string inside Sonnet
  transcripts is in a tool definition, not a served message). First-session workers: the served id
  comes from the API error events of the failed batches (`claude-opus-5-5`, `claude-sonnet-5-5`); for
  first-session batches that completed I did not re-read the transcripts, so their served id is
  inferred from the alias and marked "(inferred)".
- Model choice rule: one Opus and one Sonnet wherever two independent annotators, raters or readers
  are needed, so the pair's errors are less correlated than two runs of one model; Opus for the
  adjudicator roles the protocol assigns to Opus; Sonnet for bounded retrieval; the built-in
  web-fetch agent for raw page and file fetches.
- Every second-session prompt began with `ROLE: bounded specialist` and gave the exact output path
  under `lead/`. No second-session worker wrote outside `lead/`.

## First session (19:51-20:05 EST, ended by the shared usage cap)

| # | Task | Requested | Served | What came back | How it was used |
|---|---|---|---|---|---|
| 1 | Pilot annotator A, boxes on PIL01-03 | opus | claude-opus-5-5 (inferred) | 16 faces; 8 points of tool and guide feedback | Instrument check only. Guide clarified, `check --enhance` added. Not in any result. |
| 2 | Pilot annotator B, boxes on PIL01-03 | sonnet | claude-sonnet-5-5 (inferred) | 16 faces; feedback | Pilot agreement 16/16 matched, median IoU 0.73 (RESULTS 1.2). |
| 3 | Literature L1: detection, quality, licenses | sonnet | claude-sonnet-5-5 (inferred) | `work/lit/L1_detection_quality.md` (written to a mistyped sibling path; copied in by the lead) | Source list for LITERATURE.md sections 1-3. |
| 4 | Literature L2: dating, OCR, licenses | sonnet | claude-sonnet-5-5 (inferred) | `work/lit/L2_dating_ocr.md` | LITERATURE.md sections 4-6. |
| 5 | Studio active years (E3c) | sonnet | claude-sonnet-5-5 (inferred) | `work/studios/STUDIOS.md`: 1 of 5 studios documented at its address | The E3c result (RESULTS 3.4). |
| 6 | Fetch YuNet weights and license | web-fetch agent | not recorded | ONNX file (232,589 bytes), MIT license text, demo defaults | Detector system Y in E1; provenance file. |
| 7 | Annotator A, sample D, batches A1 and A4 | opus | claude-opus-5-5 (inferred) | complete, schema-valid files | Part of the 22 annotator-A files that survived. |
| 8 | Annotator A, batches A2, A3, A5-A13 | opus | claude-opus-5-5 (error events) | **FAILED** on HTTP 429 (usage cap) or never started; a few per-image files had been written before the failure | Only complete, schema-valid per-image files were kept (they are among the 22). Nothing else used. |
| 9 | Annotator B, sample D, batches B1-B4, B6-B12 | sonnet | claude-sonnet-5-5 (inferred) | complete files | Part of the 74 annotator-B files. |
| 10 | Annotator B, batches B5, B13, B14 | sonnet | claude-sonnet-5-5 (error events) | **FAILED** on HTTP 429; partial files | Valid per-image files kept; 13 sample-D photos never got an annotator-B file. |
| 11 | Readers A1-A4 (Opus) and B1-B2 (Sonnet) | opus / sonnet | claude-opus-5-5 / claude-sonnet-5-5 (error events) | **FAILED** on HTTP 429; 9 reader-A and 17 reader-B per-image files survived | Valid files kept and used in E3a/E4. |
| 12 | Six further dispatches | opus / sonnet | none | **REJECTED** by the provider's concurrency cap (20) before starting | Nothing. Led to the 3-worker limit in the second session. |

## Second session (22:55 EST onward; at most 3 workers at once)

| # | Task | Requested | Served | What came back | How it was used |
|---|---|---|---|---|---|
| 13 | Annotator A, 12 photos (D035, D044, D050, D012, D018, D025-D027, D031-D034) | opus | claude-opus-5-5 | 12 files, 201 boxes (162 in D025); 152 tool calls, 247k tokens, 12 min | E1 ground truth (47 doubly annotated photos). |
| 14 | Annotator A, 13 photos (D055, D069, D036-D042, D046, D047, D049, D054) | opus | claude-opus-5-5 | 13 files, 57 boxes; 157 tool calls, 234k tokens, 9 min | E1 ground truth. |
| 15 | Colour-mode rater B, 120 thumbnails | sonnet | claude-sonnet-5-5 | `out/colB/labels.json`, 120 labels; 70k tokens. Its self-reported counts did not add up; I recounted from the file. | E2b reference and E3b sets K and M. |
| 16 | Colour-mode rater A, 120 thumbnails | opus | claude-opus-5-5 | `out/colA/labels.json`, 120 labels; 74k tokens | Same. Agreement with rater B 120/120; its tool trace shows it opened only the 14 sheets. |
| 17 | Face-legibility rater B, batch 1 (86 crops) | sonnet | claude-sonnet-5-5 | `out/qualB/b1.json`; 37k tokens | E2a. |
| 18 | Face-legibility rater A, batch 1 (86 crops) | opus | claude-opus-5-5 | `out/qualA/b1.json`; 42k tokens | E2a. |
| 19 | Reader B, 5 photos (R002, R011, R012, R031, R032) | sonnet | claude-sonnet-5-5 | 5 files; 53k tokens | E3a/E4 double reads. |
| 20 | Reader A, 13 photos (R003-R010, R013, R014, R017, R019, R020) | opus | claude-opus-5-5 | 13 files; 124 tool calls, 159k tokens, 7 min | E3a/E4: brings double-read photos to 22 and agreed gold years to 3. |
| 21 | License and catalogue re-check (6 raw URLs) | web-fetch agent | not recorded | verbatim license sentences for InsightFace and YuNet, SCRFD AP table, two NYPL catalogue JSON records | LITERATURE.md "VERIFIED (raw)" rows; RESULTS 3.4 (the lead's own re-opening of two studio sources). |
| 22 | Face-legibility rater B, batch 2 (208 crops) | sonnet | claude-sonnet-5-5 | `out/qualB/b2.json`; 53k tokens | E2a final (294 faces). |
