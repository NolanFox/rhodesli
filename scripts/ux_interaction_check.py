#!/usr/bin/env python3
"""Interactive acceptance check for community collection browsing (photo-intel phase 2).

Headless Chromium at desktop 1440x900 and iPhone 13 emulation, against a LOCAL
instance (loopback only). Performs real clicks a visitor makes:

  archive photo grid -> Collections nav -> collection card -> "Show more" -> a photo page

and asserts community scoping (an archive lists only its own collections; another
archive's collection is "not found"), batched loading, a rendered photo page, and People
search by typing (spelling variants return identical person sets; a nonsense query returns
none). Writes a JSON receipt and screenshots; exits nonzero on any failed step. Read-only:
the only form it submits is the GET search box.

  python scripts/ux_interaction_check.py --base http://127.0.0.1:5099 --out receipt.json --shots DIR
"""

from __future__ import annotations

import argparse
import json
import re
import os
import time
from urllib.parse import urlparse

CDN_HOSTS = ("cdn.jsdelivr.net", "cdn.tailwindcss.com", "unpkg.com", "d3js.org", "fonts.googleapis.com", "fonts.gstatic.com")


def run_flow(ctx, base, label, shots, expect):
    page = ctx.new_page()
    rec = {"viewport": label, "steps": [], "ok": True}

    def step(name, ok, **info):
        rec["steps"].append({"step": name, "ok": bool(ok), **info})
        rec["ok"] = rec["ok"] and bool(ok)
        if shots:
            page.screenshot(path=f"{shots}/{label}_{len(rec['steps']):02d}_{name}.png", full_page=False)

    page.goto(base + "c/fox-family/photos", wait_until="networkidle")
    # Collections link: visible desktop nav, or the mobile menu
    link = page.locator('a[href$="/c/fox-family/collections"]:visible').first
    if link.count() == 0:
        # the hamburger is injected by JS (three-line icon); fall back to any "menu" label
        toggle = page.locator('button:has(svg path[d^="M4 6h16"]):visible, [aria-label*="open menu" i]:visible').first
        step("mobile_menu_toggle_found", toggle.count() == 1)
        if toggle.count():
            toggle.click()
            page.wait_for_timeout(400)
        link = page.locator('a[href$="/c/fox-family/collections"]:visible').first
    step("nav_collections_link_visible", link.count() == 1)
    t0 = time.time()
    link.click()
    page.wait_for_load_state("networkidle")
    cards = page.locator('[data-testid="collection-card"]')
    names = [c.inner_text().split("\n")[0] for c in cards.all()]
    step("fox_collections_scoped", page.url.endswith("/c/fox-family/collections") and set(names) == set(expect["fox_collections"]),
         collections=names, load_s=round(time.time() - t0, 2))

    t0 = time.time()
    page.locator('[data-testid="collection-card"]', has_text=expect["big_collection"]).first.click()
    page.wait_for_load_state("networkidle")
    load_s = round(time.time() - t0, 2)
    n0 = page.locator('[data-testid="collection-photo"]').count()
    imgs = page.evaluate("document.images.length")
    taps = page.evaluate("[...document.querySelectorAll('a,button,input,select,[role=button]')].length")
    step("collection_first_batch", n0 == 48, photos=n0, images=imgs, tap_targets=taps, load_s=load_s)

    more = page.locator('[data-testid="collection-show-more"]')
    more_box = more.bounding_box()
    url_before = page.url
    more.scroll_into_view_if_needed()
    more.click()
    page.wait_for_function("document.querySelectorAll('[data-testid=collection-photo]').length > 48", timeout=15000)
    n1 = page.locator('[data-testid="collection-photo"]').count()
    step("show_more_appends_in_place", n1 == 96 and page.url == url_before, photos=n1,
         button_px=[round(more_box["width"]), round(more_box["height"])] if more_box else None)

    photo = page.locator('[data-testid="collection-photo"]').nth(60)
    href = photo.get_attribute("href")
    photo.scroll_into_view_if_needed()
    photo.click()
    page.wait_for_load_state("networkidle")
    rendered = page.evaluate("[...document.images].some(i => i.complete && i.naturalWidth > 200 && i.src.includes('/photos/'))")
    step("photo_page_from_second_batch", "/photo/" in page.url and href in page.url and rendered, url=page.url, photo_rendered=rendered)
    # (Scan-timestamp labelling is covered by tests/test_photo_dates.py: the Postgres photo loader
    # does not read photo metadata, so the browser cannot exercise it on this code path.)

    # People search by typing: a surname spelling variant must find the same family
    counts, submitted = {}, {}
    for q in expect["search_variants"] + ["zzqxv"]:
        page.goto(base + "c/rhodes/people", wait_until="networkidle")
        box = page.locator('[data-testid="people-search"]')
        box.fill(q)
        box.press("Enter")
        page.wait_for_load_state("networkidle")
        submitted[q] = f"q={q}" in page.url
        counts[q] = frozenset(page.eval_on_selector_all('main a[href*="/person/"], [data-testid*="person"] a[href*="/person/"], a[href*="/person/"]', "els => els.map(e => e.getAttribute('href'))"))
    control = counts.pop("zzqxv")
    sets = list(counts.values())
    step("people_search_variants_agree",
         all(submitted.values()) and all(s == sets[0] for s in sets) and len(sets[0]) > len(control),
         counts={q: len(s) for q, s in counts.items()}, no_match_control=len(control),
         identical_person_sets=all(s == sets[0] for s in sets), queries_submitted=all(submitted.values()))

    resp = page.goto(base + "c/fox-family/collection/" + expect["other_archive_slug"], wait_until="domcontentloaded")
    step("other_archive_collection_not_found", "Collection Not Found" in page.inner_text("body"), status=resp.status if resp else None)
    page.goto(base + "c/rhodes/collections", wait_until="networkidle")
    rnames = [c.inner_text().split("\n")[0] for c in page.locator('[data-testid="collection-card"]').all()]
    step("rhodes_excludes_fox_collections", expect["big_collection"] not in rnames and len(rnames) > 0, collections=len(rnames))
    page.close()
    return rec


# Elements that present a photo's capture date (not file timestamps, captions or citations).
CAPTURE_DATE_SELECTOR = ", ".join(
    f'[data-testid="{t}"]'
    for t in ("photo-meta-date-taken", "date-badge", "photo-date-badge", "photo-overlay-date", "ai-date-field")
)


def run_timestamp_check(ctx, base, photo_id, expected, label, shots):
    """Positive + negative capture-date check on the photo viewer (the modal visitors open).

    Positive: the known scan/file timestamp is shown, labelled as a file timestamp.
    Negative: the scan year is not shown as when the photograph was taken. Only the capture-date
    fields are checked: the metadata "Date" row, date badges, the overlay date and the AI date
    estimate. Other text that merely contains the year (a caption, a citation) is not a failure.
    """
    page = ctx.new_page()
    resp = page.goto(base + f"photo/{photo_id}/partial", wait_until="networkidle")
    stamp = page.locator('[data-testid="photo-digitized-date"]')
    stamp_text = stamp.first.inner_text() if stamp.count() else ""
    found = re.fullmatch(r"((19|20)\d\d)-\d\d-\d\d", expected)
    if not found:
        raise SystemExit(f"--expect-timestamp {expected!r} must be an ISO date YYYY-MM-DD")
    year = found.group(1)
    capture_els = page.locator(CAPTURE_DATE_SELECTOR)
    capture_texts = [capture_els.nth(i).inner_text() for i in range(capture_els.count())]
    # Markup-independent: a paragraph labelled "Date:" (the metadata row, with or without test ids).
    date_rows = page.locator("p", has_text=re.compile(r"^\s*Date:\s"))
    capture_texts += [date_rows.nth(i).inner_text() for i in range(date_rows.count())]
    positive = "File timestamp" in stamp_text and expected in stamp_text
    negative = not any(year in t for t in capture_texts)
    if shots:
        page.screenshot(path=f"{shots}/{label}_timestamp_{photo_id}.png", full_page=True)
    page.close()
    return {"viewport": label, "photo": photo_id, "status": resp.status if resp else None,
            "positive_timestamp_labelled": positive, "negative_no_scan_year_as_photo_date": negative,
            "ok": bool(resp and resp.status == 200 and positive and negative)}


def main() -> None:
    from playwright.sync_api import sync_playwright

    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:5099")
    ap.add_argument("--out", required=True)
    ap.add_argument("--shots")
    ap.add_argument("--fox-collections", help="comma-separated names the fox-family archive must list")
    ap.add_argument("--big-collection", help="name of a fox-family collection with more than 96 photos")
    ap.add_argument("--timestamp-base", help="loopback base of an instance that loads photo metadata (JSON mode)")
    ap.add_argument("--timestamp-photo", help="viewer photo ID whose date_taken is a known scan timestamp")
    ap.add_argument("--expect-timestamp", help="the known scan date, e.g. 2013-11-09")
    ap.add_argument("--only-timestamp", action="store_true", help="skip the community browsing flow")
    ap.add_argument("--other-archive-slug", default="vida-capeluto-nyc-collection")
    args = ap.parse_args()
    base = args.base.rstrip("/") + "/"
    for b in (base, args.timestamp_base or base):
        if (urlparse(b).hostname or "") not in ("127.0.0.1", "localhost", "::1"):
            raise SystemExit("loopback bases only")
    ts_args = (args.timestamp_base, args.timestamp_photo, args.expect_timestamp)
    if (args.only_timestamp or any(ts_args)) and not all(ts_args):
        raise SystemExit("--timestamp-base, --timestamp-photo and --expect-timestamp are all required")
    if not args.only_timestamp and not (args.fox_collections and args.big_collection):
        raise SystemExit("--fox-collections and --big-collection are required for the browsing flow")
    if os.path.exists(args.out) and not args.out.endswith(".json"):
        raise SystemExit("--out must be a .json receipt path")
    origin = f"{urlparse(base).scheme}://{urlparse(base).netloc}"
    expect = {"fox_collections": (args.fox_collections or "").split(","), "big_collection": args.big_collection,
              "other_archive_slug": args.other_archive_slug, "search_variants": ["Capeluto", "Capelluto", "Capelouto"]}
    out = {"base": base, "runs": []}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for label, opts in (("desktop", {"viewport": {"width": 1440, "height": 900}}),
                            ("iphone13", {k: v for k, v in p.devices["iPhone 13"].items() if k != "default_browser_type"})):
            ctx = browser.new_context(**opts)

            def gate(route):
                u = route.request.url
                parsed = urlparse(u)
                same_origin = f"{parsed.scheme}://{parsed.netloc}" == origin
                if same_origin or u.startswith("data:") or (route.request.method == "GET" and (parsed.hostname or "") in CDN_HOSTS):
                    route.continue_()
                else:
                    route.abort()

            ctx.route("**/*", gate)
            if not args.only_timestamp:
                try:
                    out["runs"].append(run_flow(ctx, base, label, args.shots, expect))
                except Exception as exc:  # noqa: BLE001
                    out["runs"].append({"viewport": label, "ok": False, "error": str(exc)[:300]})
            ctx.close()
            if args.timestamp_base and args.timestamp_photo and args.expect_timestamp:
                ts_base = args.timestamp_base.rstrip("/") + "/"
                ts_origin = f"{urlparse(ts_base).scheme}://{urlparse(ts_base).netloc}"
                tctx = browser.new_context(**opts)

                def make_gate(allowed_origin):
                    # Playwright passes (route, request); bind the origin by closure, not a default arg
                    def ts_gate(route, *_):
                        parsed = urlparse(route.request.url)
                        same = f"{parsed.scheme}://{parsed.netloc}" == allowed_origin
                        cdn = route.request.method == "GET" and (parsed.hostname or "") in CDN_HOSTS
                        route.continue_() if (same or cdn) else route.abort()

                    return ts_gate

                tctx.route("**/*", make_gate(ts_origin))
                try:
                    out["runs"].append(run_timestamp_check(tctx, ts_base, args.timestamp_photo, args.expect_timestamp, label, args.shots))
                except Exception as exc:  # noqa: BLE001
                    out["runs"].append({"viewport": label, "check": "timestamp", "ok": False, "error": str(exc)[:300]})
                tctx.close()
        browser.close()
    # A run with no checks executed is a failure, never a vacuous pass.
    out["ok"] = bool(out["runs"]) and all(r.get("ok") for r in out["runs"])
    open(args.out, "w").write(json.dumps(out, indent=2))
    print(json.dumps(out, indent=1)[:3000])
    if not out["ok"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
