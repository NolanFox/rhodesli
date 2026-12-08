---
name: ux-review
description: 'Spawn a UX review subagent that examines all screenshots taken by
  Claude Chrome or Playwright. Evaluates design quality, finds visual bugs, and
  resolves bugs via a separate git worktree and subagent. MUST run after any
  session that changes UI. Invoked automatically at session end.'
---

# UX Review Skill

## Trigger
Run after ANY session that modifies app/main.py, static/, or templates.
Run at session end as part of Act 7 verification.

## Steps

### 0. Headless baseline (no shared browser)
`python scripts/ux_diagnostic.py --base <url> --out ux.json --shots <dir>` crawls read-only
pages at 1440x900 and iPhone 13 emulation: status, console errors, horizontal overflow,
sidebar coverage, tap targets <32 px, broken images and same-origin links (mutating routes
skipped). Rerun after changes and diff the JSON.

Seeded local environment (photo-intel phase 2): `scripts/build_local_fixture.py --data <snapshot>
--out <dir> --fox-collections "<names>"`, then run the app with `RHODESLI_FIXTURE_DIR=<dir>
DATA_SOURCE=postgres DATA_DIR=<COPY of the snapshot> PHOTOS_DIR=<raw_photos>` (no SUPABASE_URL; the
stand-in refuses to start next to a real database and never persists writes). Pass `--allow-cdn` to the
diagnostic: blocking the site's own Tailwind/htmx CDN files produces false overflow and broken layouts.
Then `scripts/ux_interaction_check.py` performs real clicks (menu, collections, Show more, a photo,
People search with spelling variants) on both viewports and writes a receipt.
Lessons: screenshot right after an htmx swap can show black images that are still loading; check
`naturalWidth` before calling it a defect. Kill the dev server by port, not by name, before a restart
(an old server on the port silently serves the old code).

### 1. Collect Screenshots
Gather ALL screenshots from current session:
- `docs/screenshots/session-*/*.png`
- `/tmp/*.png` (Claude Chrome captures)
- Any Playwright captures

### 2. Spawn Worktree Subagent
Create worktree `session-NN/ux-fixes` for isolated fixes.

### 3. Evaluate Each Screenshot Against Criteria
- Touch targets >= 44px on mobile
- WCAG AA contrast ratios
- Layout consistency across pages
- No broken images, cut-off text, missing icons
- Navigation flows work (links lead to expected pages)
- Responsive at 375px, 768px, 1024px viewports
- Visual hierarchy is clear
- Empty states handled gracefully
- Face photos are dominant (60%+ of card visual weight)
- Action buttons are discoverable
- Text is readable at default zoom

### 4. Fix Bugs in Worktree
For each bug found:
1. Fix in the worktree branch
2. Screenshot the fix
3. Log finding with before/after evidence

### 5. Merge Back
Merge worktree to main after all fixes.

### 6. Log Results
Append to session log:
```
## UX Review
- Bugs found: N
- Fixed: N
- Deferred: N (with reasons for each)
```
