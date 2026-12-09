---
description: "Protocol for modifying ML code. Use whenever editing rhodesli_ml/ or core/*.py files that affect ML behavior."
---
# ML Code Modification Protocol

## Before making changes:
1. Read the relevant section of ALGORITHMIC_DECISIONS.md
2. Read any referenced PRDs (docs/prds/)
3. Understand the current behavior and why it exists

## After making changes:
1. Update ALGORITHMIC_DECISIONS.md with new AD entry:
   - Decision title
   - What was decided
   - What alternatives were considered and rejected
   - Why this approach was chosen
   - Source/breadcrumb to prior decisions
2. Run: `pytest rhodesli_ml/tests/ -v`
3. Run: `pytest tests/ -x -q --ignore=tests/e2e/`
4. If tests fail, fix before proceeding

## Invariants:
- Gatekeeper pattern: ML outputs are PROPOSALS until admin accepts
- Confirmed data feeds back as ground truth anchors
- Never overwrite user-entered data with ML predictions

## Evaluation gate for matcher / recognizer / threshold changes (AD-253, 2026-12-08)
Never judge a matcher change on aggregate rank-1 or a top-k shortlist. Run, offline:
1. `python -m rhodesli_ml.evaluation.face_crop_cache --embeddings data/embeddings.npy --repo-root . --out <scratch>/face_cache.npz` (~12 min CPU; reproduces stored vectors exactly)
2. `python scripts/run_identity_benchmark.py --data-dir data --cache <cache> --photo-years <coral.json> [--extra-emb NAME=shadow.npy] --out <receipt>`
3. Read the **age-gap holdout** (>=20y, >=30y) and **open-set DIR at FPIR 5%**, not "all".
   Report paired deltas with identity-bootstrap CIs; a CI that includes 0 is not a gain.
4. Robustness: `scripts/run_degradation_benchmark.py`; stratify by identity (one person holds
   241 of 635 anchors) before believing a pooled gain, and withhold whole exposure groups, never
   single faces (a per-face holdout leaked mis-dated copies and overstated >=20y by 4.8 pt).
Lessons: labels exclude model candidates; one sitting = one exposure group; labeled anchors are
far larger faces than unlabeled ones (1.1% vs 12.4% under 48 px), so the benchmark understates
low-resolution difficulty; challenger embeddings go to shadow files, never `embeddings.npy` (AD-002).


## Dating and transcription checks (photo-intel phase 2, AD-256)
- Never use `photo_index.date_taken` with a time of day as a capture year; use `core/photo_dates.py`.
- Treat CORAL and Gemini dates as estimates (E1/E2). CORAL possibly dates color prints too early (rate and cause unknown) and
  gives copies of one negative years up to 8 apart (27 within one sitting); Gemini dates made with GEDCOM context must not feed
  chronology checks (circular). Check estimates against print color (`scripts/run_dating_color_check.py`)
  and against on-object dates before trusting a rate.
- Transcription (exploratory: reference readings mostly made after seeing Gemini): Gemini pooled CER
  0.27 on 12 items, with fluent wrong names; Apple Vision 0.49; TrOCR 0.84-0.87. Date digits and studio names need a person's check. Build gold
  readings blind to model output.
- Detection: same-detector re-find rates are consistency checks, not recall; sample zero-face photos
  before claiming misses.
