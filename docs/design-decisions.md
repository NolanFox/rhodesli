# Design Decisions

This document tracks product and UX decisions. Each entry is authoritative and should not be revisited without explicit discussion.

---

## D1: Photo Browser Scope

**Date:** 2026-01-29
**Status:** Decided

**Context:** Users need to browse photos globally, not just through identity-grouped faces.

**Decision:** Separate route `/photos` with dedicated light-table surface.

**Rationale:**
- Main dashboard remains identity-focused
- Enables future filtering/sorting without cluttering identity review
- Clear mental model: "review identities" vs "browse photos"

**Tradeoffs:**
- Additional route to maintain
- Navigation between views requires clear affordances

---

## D2: Skip vs Reject Semantics

**Date:** 2026-01-29
**Status:** Decided

**Context:** Need to distinguish between "I don't know" and "These are NOT the same person."

**Decision:** Split semantics with distinct actions.

| Action | Meaning | Recoverable | Generates Signal |
|--------|---------|-------------|------------------|
| Skip | Temporary deferral | Yes | No |
| Reject ("Not Same Person") | Strong negative | No (intentional) | Yes (`negative_ids`) |

**Rationale:**
- Epistemic humility: uncertainty is not rejection
- Negative signals must be explicit and intentional
- Skip supports iterative review over time

**Tradeoffs:**
- Two actions instead of one increases UI complexity
- Must clearly communicate difference to users

---

## D3: Pagination Strategy

**Date:** 2026-01-29
**Status:** Decided

**Context:** Find Similar returns limited results; users need to see more.

**Decision:** Explicit "Load More" button.

**Rationale:**
- HTMX-compatible with modal-first navigation
- User controls when to load more (no surprise fetches)
- Simpler than infinite scroll state management

**Tradeoffs:**
- Requires explicit user action
- Must track offset state

---

## D4: Navigation Model

**Date:** 2026-01-29
**Status:** Decided

**Context:** Clicking faces/photos created confusing navigation state.

**Decision:** Modal-first navigation for photo context.

**Rationale:**
- Preserves identity-review flow
- Back button behaves predictably (closes modal, not page exit)
- Reduces context switching

**Tradeoffs:**
- Modals have accessibility considerations
- Deep linking to specific photos requires separate handling

---

## DD-001: Archival Aesthetic Direction

**Date:** 2026-02-25
**Status:** Decided
**Session:** 69 (Subagent A)

**Context:** The Rhodesli heritage archive serves a community preserving the memory of the Jewish Community of Rhodes. The existing dark theme (cold slate grays) felt more like a developer tool than a museum exhibition. Community members sharing photos on Facebook expect warmth and respect for historical content. Lesson 84 explicitly calls for "Museum-quality design for ML demos -- editorial feel beats developer utility."

**Decision:** Adopt an "editorial archival" aesthetic direction across the application:
- **Typography**: Playfair Display (serif) via Google Fonts CDN for all display headings, identity names, and branding. Configured as both `font-display` and `font-serif` in Tailwind.
- **Color palette**: Warm tones (amber-900, #2a241e, #3d3428) replacing cold slate for card backgrounds and borders, evoking aged paper and physical photographs.
- **CSS classes**: Three new archival classes (`.face-card-archival`, `.identity-card-archival`, `.photo-card-frame`) with warm gradients and shadows that suggest mounted prints.

**Alternatives Considered:**
1. **System serif only (Georgia)**: Would work without a CDN dependency, but Georgia lacks the distinctive character needed for an editorial feel.
2. **Cormorant Garamond**: Beautiful serif, but thinner strokes make it less legible at small sizes on face cards.
3. **Full warm background (cream/parchment)**: Tested but clashed with the existing dark mode. Warm accents within dark chrome was a better compromise.

**Rationale:**
- Playfair Display is a transitional serif that evokes late 19th / early 20th century typography, matching the period of many Rhodes archive photographs.
- Warm card backgrounds create a psychological bridge between "viewing a database" and "handling family photographs."
- Subtle sepia filter on face crop images reinforces the archival context without obscuring detail.
- Google Fonts CDN has global edge presence and is free -- no performance or cost concern.

**Tradeoffs:**
- +3 HTTP requests at page load (preconnect + font CSS + font files). Mitigated by `display=swap` to avoid FOIT.
- Font-display class name could collide with future Tailwind releases, but we define it in custom CSS which takes precedence.

**Revisit If:** Community feedback indicates the warm styling feels inappropriate, or if Tailwind CSS v4 ships a native `font-display` utility.

---

## DD-002: Face Card Layout Improvements

**Date:** 2026-02-25
**Status:** Decided
**Session:** 69 (Subagent A)

**Context:** Single-photo face cards in the identity browse view were visually heavy: 2-column layout at mobile, 4 at desktop, with cold slate backgrounds, heavy shadows, and excessive padding. For identities with many faces, the cards wasted enormous vertical space.

**Decision:** Redesign face cards and identity cards for compactness and warmth:
1. **Face card**: Reduced padding (p-2 to p-1.5), warm gradient background via `.face-card-archival`, amber-tinted border, lighter sepia filter (0.3 to 0.15 for more detail).
2. **Face grid density**: Changed from `grid-cols-2/3/4` to `grid-cols-3/4/5/6` -- 50% more faces visible per row on desktop.
3. **Identity card**: Replaced `bg-slate-800 border-slate-700` with `.identity-card-archival` warm gradient.
4. **Focus card**: Same archival treatment as identity cards.
5. **Photo detail person cards**: Added `.photo-card-frame` for the mounted-print aesthetic, warm hover state.

**What Changed (per component):**
| Component | Before | After |
|-----------|--------|-------|
| Face card bg | `bg-slate-700 border-slate-600 p-2` | `.face-card-archival p-1.5` (warm gradient) |
| Face card image border | `border-slate-600 bg-slate-700` | `border-amber-900/30 rounded-sm` |
| Face card sepia | `sepia-[.3]` | `sepia-[.15]` (lighter for more detail) |
| Face grid cols (desktop) | `md:grid-cols-4` | `md:grid-cols-5 lg:grid-cols-6` |
| Identity card | `bg-slate-800` | `.identity-card-archival` (warm gradient) |
| Focus card | `bg-slate-800` | `.identity-card-archival` |
| Photo person card | `bg-slate-800/50` | `.photo-card-frame` |
| Identity name H3 | `font-serif` | `font-display` (Playfair Display) |

**Rationale:**
- 6-column layout at lg means an identity with 8 faces fits in ~1.3 rows instead of 2 rows, dramatically reducing scroll.
- Lighter sepia (0.15 vs 0.3) preserves face detail while still cueing "archival."
- Warm gradient backgrounds on cards create visual separation without the harsh border effect of cold slate.
- All changes are CSS-only -- no data model, route, or logic changes.

**Tradeoffs:**
- Smaller face cards may be harder to distinguish at a glance on very small screens. Mitigated by keeping 3 columns (not 4+) at mobile.
- Warm backgrounds may reduce contrast for light-skinned historical photographs. The sepia filter reduction helps compensate.

**Revisit If:** Admin feedback finds faces too small at the 6-column density.

---

## DD-008: GEDCOM Diff Preview + Current-Graph Tree Overlay

**Date:** 2026-03-11  
**Status:** Decided

**Context:** The GEDCOM admin page previously exposed only a thin change summary,
and the tree still depended on stale JSON GEDCOM edges even after versioned
Supabase imports existed.

**Decision:** Surface GEDCOM changes as an audit-first admin preview and treat
current Supabase GEDCOM relationships as the authoritative GEDCOM graph:
1. upload preview shows parsed counts, per-entity deltas, sample changes, and
   detected redirects before apply
2. apply is blocked when the rich GEDCOM schema is missing
3. `data/relationships.json` is kept as a manual overlay, not the primary
   GEDCOM relationship source

**Rationale:** GEDCOM updates change a connected family graph. The safe UX is a
review surface that makes the blast radius visible before apply, and a tree
that reflects the latest current GEDCOM state instead of stale exported JSON.

**Tradeoffs:** The admin preview is denser and more technical, but it is an
admin-only surface where audit clarity matters more than simplification.

**Revisit If:** The preview becomes too noisy to review without additional
change bucketing or filtering.

---

## Template for New Decisions

```markdown
## D[N]: [Title]

**Date:** YYYY-MM-DD
**Status:** Proposed | Decided | Superseded

**Context:** [What problem or question prompted this?]

**Decision:** [What was decided?]

**Rationale:** [Why this option?]

**Tradeoffs:** [Known downsides or risks]

**Revisit If:** [Conditions that would warrant reconsideration]
```

---

## DD-019 · Keep the archive and date evidence in view

**2026-12-11 · Proposed for review**

A visitor searching a collection should stay in that archive. The photo grid
now uses a native GET form with one archive-scoped action for the search box,
submit button and all three selectors. Resetting a filter clears that value.
An empty search offers a way back to the selected archive. Its name stays
visible in the header and in the footer where one is present.

The grid groups dated photos by the same representative year as the timeline.
Each chip counts the current results after the other filters. Unknown dates
stay under All and appear last in either date order. A range spanning two
decades is counted once, in the decade containing its midpoint.

The standalone print and both timeline batches use the capture-date resolver.
The print stays centered above the controls. Its date summary shows the archive
entry, a labelled estimate, or an unknown date. A reviewed estimate retains
its status and range. A symmetric margin applies only around the actual best
year when the two bounds are equidistant. Separate text identifies a camera
or scanner timestamp. Disclosure controls remain keyboard and touch accessible.

The timeline sorts by the resolver's representative year, retaining the literal
date or estimate on the card. Wide ranges and decade-only labels cannot supply
age badges. On small screens the filter panel scrolls away so it cannot cover
the next print. The existing collection grid still appends batches of 48.

**Local verification**

Run these from the checkout root in the existing environment. Keep output and
cached third-party files outside the repository.

```sh
out=$(mktemp -d)
python -m scripts.ux_date_journey --assets "$out/assets" --fetch-assets --out "$out/run"
pytest -q tests/test_visitor_date_evidence.py
```

The first command fetches the site's static scripts and fonts. Omit
`--fetch-assets` for subsequent runs using the same cache and a new output
directory. The browser uses a synthetic in-process archive with no accounts,
faces or app startup jobs. It exercises JSON date metadata and in-memory
membership, so it cannot establish production loader parity or authorization.

The follow-up geometry check sorts rendered rectangles by row then column and compares the visible order with the chronological order. Date sorts use grid rows so adding another batch cannot rebalance earlier cards into a different reading order. Other sorts retain the existing masonry layout. A separate tab checks that the final photo opens.

### Visitor follow-up on the archive and evidence journey

Search keeps the archive in the header, form and canonical link. Three examples
use ordinary collection questions. The drawer takes keyboard focus when opened
and returns it on dismissal. Timeline pages must keep their order and exhaust
the list, including when a batch spans more than one calendar year.

A date used to sort a photograph can be less specific than the evidence a
visitor sees. Keep the displayed month, range or qualification when sorting and
when showing search results. State a confidence only when a source supplies it.
A file timestamp has a separate label from the date of the photograph.

The synthetic journey passed 34 steps at each of two viewport widths. An
additional Chromium check in `tests/acceptance/navigation_focus.py` exercises
keyboard behavior with cached assets at 390 and 1440 pixels. The combined
archive and date-adapter paths require their own review.

### Visitor follow-up on date consistency and navigation

An empty search document cannot erase a more precise date. Print, Estimate,
gallery and timeline share the same registry lookup. Keep conflicting estimates
together with their own ranges. When equally precise estimates disagree, the
last usable index entry is the display choice and the disagreement is retained.
This tie break is a presentation rule. It does not establish the capture year.

Date search includes label records with a nested estimate and no scalar year.
Display the source and precision of the selected date in the result and when
sharing it. Keep navigation and sign-in links in the current archive. Put the
main landmark after navigation and move focus to the year when the visitor
opens the correction form.

The second independent suite found 20 failures in 87 checks before this change.
All 87 passed locally after the corrections. Keyboard checks covered the narrow
320-pixel view and desktop. Each 34-step journey also passed at 390 and 1440
pixels using synthetic records and cached assets. No live accounts were used.

For matching years, keep the whole observation with the most date detail.
Search archive dates even without a matching model label. Compare uses the
shared mobile menu and names each upload slot. Estimate moves keyboard focus
to the first new photo. Sign-in retries keep the archive return path.
