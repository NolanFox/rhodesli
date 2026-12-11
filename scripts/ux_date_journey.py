"""Run from the checkout root with python -m scripts.ux_date_journey --out DIR --assets CACHE.

Real browser interactions against the ASGI app, entirely in memory. The optional
--fetch-assets flag prefetches only these public styles/scripts and their fonts.
No browser requests are sent to CDNs. Reuse the cache to compare revisions.
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import parse_qs, urljoin, urlparse

from scripts.ux_date_fixture import visitor, photo_id
from scripts.ux_diagnostic import PAGE_PROBE_JS

ORIGIN = "http://127.0.0.1"
ARCHIVE = "/c/fox-family"
ASSETS = (
    "https://cdn.tailwindcss.com/",
    "https://unpkg.com/hyperscript.org@0.9.12",
    "https://cdn.jsdelivr.net/npm/htmx.org@2.0.7/dist/htmx.js",
    "https://cdn.jsdelivr.net/gh/answerdotai/fasthtml-js@1.0.12/fasthtml.js",
    "https://cdn.jsdelivr.net/gh/answerdotai/surreal@main/surreal.js",
    "https://cdn.jsdelivr.net/gh/gnat/css-scope-inline@main/script.js",
    "https://fonts.googleapis.com/css2?family=Playfair+Display:ital,wght@0,400;0,600;0,700;1,400&display=swap",
)


def load_assets(cache, fetch):
    """Use a separate credential-free client, with exact URL and same-host redirect checks."""
    import httpx

    cache.mkdir(parents=True, exist_ok=True)
    assets = {}
    urls = list(ASSETS)
    for url in urls:
        file = cache / hashlib.sha256(url.encode()).hexdigest()
        if not file.exists() and fetch:
            current = url
            for _ in range(4):
                response = httpx.get(current, trust_env=False, timeout=15)
                if not response.is_redirect:
                    response.raise_for_status()
                    file.write_bytes(response.content)
                    break
                current = urljoin(current, response.headers["location"])
                if (urlparse(current).scheme, urlparse(current).netloc) != ("https", urlparse(url).netloc):
                    raise ValueError("Unexpected CDN redirect")
        body = file.read_bytes()
        mime = "application/javascript"
        if url == ASSETS[-1]:
            mime = "text/css"
            urls.extend(set(re.findall(r"https://fonts\.gstatic\.com/s/playfairdisplay/[\w./-]+", body.decode())))
        elif url.startswith("https://fonts.gstatic.com/"):
            mime = "font/woff2" if url.endswith("woff2") else "font/ttf"
        assets[url] = (mime, body)
    return assets


def routing(client, assets, issues):
    def gate(route):
        req = route.request
        parsed = urlparse(req.url)
        if req.method == "GET" and req.url in assets:
            mime, body = assets[req.url]
            return route.fulfill(body=body, content_type=mime, headers={"Access-Control-Allow-Origin": "*"})
        if req.method == "GET" and f"{parsed.scheme}://{parsed.netloc}" == ORIGIN:
            headers = {k: v for k, v in req.headers.items() if k.startswith("hx-")}
            response = client.get(req.url, headers=headers)
            keep = {"location", "content-type", "cache-control"}
            headers = {k: v for k, v in response.headers.items() if k in keep or k.startswith("hx-")}
            if response.status_code >= 400:
                issues.append((response.status_code, parsed.path))
            return route.fulfill(status=response.status_code, headers=headers, body=response.content)
        issues.append(("blocked", parsed.hostname))
        return route.abort()

    return gate


def journey(page, out, phone, steps):
    def step(name, ok, **observed):
        page.evaluate("document.fonts.ready")
        info = page.evaluate(PAGE_PROBE_JS)
        page.screenshot(path=out / f"{name}.png", scale="css")
        nav = page.locator("nav").first
        brand = nav.locator('[data-testid="archive-name"]:visible').first
        context_ok = (
            brand.count()
            and brand.inner_text() == "Fox Family Archive"
            and nav.locator(f'a[href="{ARCHIVE}/"]').count()
            and "Jews of Rhodes" not in page.inner_text("body")
            and "Jewish community of Rhodes" not in page.inner_text("body")
        )
        steps.append(
            {
                "name": name,
                "archive_visible": bool(context_ok),
                "ok": bool(ok and context_ok) and not info["overflowX"] and not info["brokenImages"],
                "path": page.url.removeprefix(ORIGIN),
                "overflow": info["overflowX"],
                "broken": info["brokenImages"],
                **observed,
            }
        )

    def activate(control):
        if phone:
            control.tap()
        else:
            control.focus()
            control.press("Enter")
        page.wait_for_load_state("load")

    def navigate(control):
        with page.expect_navigation(wait_until="load"):
            activate(control)

    def visit(path):
        page.goto(ORIGIN + ARCHIVE + path)

    def card_links():
        return page.locator('a[href*="/photo/"]').evaluate_all("els => els.map(e => e.getAttribute('href'))")

    def photo_path(number):
        return f"{ARCHIVE}/photo/{photo_id(number)}"

    def date_text():
        section = page.get_by_test_id("photo-date-badge-section")
        return section.inner_text() if section.count() else ""

    visit("/photos")
    visible = page.locator(f'a[href$="{ARCHIVE}/collections"]:visible').first
    if not visible.count():
        activate(page.locator('button:has(svg path[d^="M4 6h16"]):visible, [aria-label*="open menu" i]:visible').first)
    navigate(visible)
    cards = page.get_by_test_id("collection-card")
    step("01-collections", cards.count() == 1 and "Test Prints" in cards.first.inner_text())
    navigate(cards.first)
    collection_url = page.url
    cards = page.get_by_test_id("collection-photo")
    step("02-first", cards.count() == 48, count=cards.count())
    more = page.get_by_test_id("collection-show-more")
    more.scroll_into_view_if_needed()
    step("02-more", "48 of 97" in more.inner_text() and more.bounding_box()["height"] >= 44)
    activate(more)
    cards.nth(95).wait_for()
    second = cards.nth(60)
    second.scroll_into_view_if_needed()
    second.locator("img").evaluate("i => i.decode()")
    step("03-append", cards.count() == 96 and page.url == collection_url, count=cards.count())
    status = page.locator("#collection-status")
    first_focus = page.evaluate("document.activeElement.dataset.position")
    more.scroll_into_view_if_needed()
    page.wait_for_function(
        """() => Array.from(document.querySelectorAll('[data-testid="collection-photo"] img'))
        .filter(i=>i.getBoundingClientRect().top<innerHeight && i.getBoundingClientRect().bottom>0)
        .every(i=>i.complete && i.naturalWidth > 0)"""
    )
    step(
        "03-next",
        "Show 1 more photo (96 of 97 shown)" in more.inner_text() and (phone or first_focus == "49"),
        first_focus=first_focus,
    )
    activate(more)
    cards.nth(96).wait_for()
    cards.nth(96).scroll_into_view_if_needed()
    page.wait_for_function(
        """() => document.querySelectorAll('[data-testid="collection-photo"] img')[96]?.naturalWidth > 0"""
    )
    hrefs = card_links()
    if status.count():
        status.scroll_into_view_if_needed()
    announced = status.inner_text() if status.count() else ""
    step(
        "03-last",
        len(hrefs) == len(set(hrefs)) == 97
        and all(h.startswith(ARCHIVE + "/photo/") for h in hrefs)
        and hrefs[-1] == photo_path(97)
        and more.count() == 0
        and "97 photos now shown" in announced,
        count=len(hrefs),
        links=hrefs,
        status=announced,
    )
    # Visit the last card in a separate tab so the collection state remains testable.
    with page.context.new_page() as last:
        last.goto(ORIGIN + hrefs[-1])
        last.locator("img.photo-hero").first.evaluate("i => i.decode()")
        assert last.url == ORIGIN + photo_path(97)
        last.screenshot(path=out / "03-last-detail.png", scale="css")
    navigate(second)
    hero = page.locator("img.photo-hero").first
    hero.evaluate("i => i.decode()")
    centered = hero.evaluate("i => Math.abs(i.getBoundingClientRect().x + i.width / 2 - innerWidth / 2) < 2")
    step(
        "04-photo",
        centered
        and page.url == ORIGIN + photo_path(61)
        and hero.evaluate("i => i.naturalWidth === 720")
        and not page.get_by_test_id("photo-inline-edit").count(),
        centered=centered,
    )
    breadcrumb = page.get_by_test_id("photo-breadcrumb")
    back_links = breadcrumb.locator("a").evaluate_all("els => els.map(e=>e.getAttribute('href'))")
    footers = page.locator("footer a").evaluate_all("els => els.map(e=>e.getAttribute('href'))")
    share = page.get_by_role("button", name="Share This Photo").first.get_attribute("data-share-url")
    targets = page.locator(
        'a[title="Previous photo"], a[title="Next photo"], [data-testid="correct-date"]'
    ).evaluate_all("els => els.map(e => [e.getBoundingClientRect().width,e.getBoundingClientRect().height])")
    step(
        "04-archive",
        back_links == [ARCHIVE + "/photos", ARCHIVE + "/collection/test-prints"]
        and len(footers) == 3
        and all(h.startswith(ARCHIVE + "/") for h in footers)
        and share == ORIGIN + photo_path(61)
        and len(targets) == 3
        and all(min(t) >= 44 for t in targets)
        and "Estimated" in page.get_by_test_id("photo-overlay-date").inner_text(),
        breadcrumb=back_links,
        footer=footers,
        share=share,
        sizes=targets,
    )
    page.get_by_test_id("photo-date-badge-section").evaluate("s => s.scrollIntoView({block:'center'})")
    text = date_text()
    badge = page.get_by_test_id("photo-date-badge").inner_text()
    step(
        "05-estimate",
        all(t in text for t in ("1936", "1932–1941", "2013-11-09", "File timestamp"))
        and "estimate" in text.lower()
        and "2013" not in badge
        and "±" not in text,
        observed=text,
    )
    disclosure = page.locator("details").filter(has_text="Wide lower margin").first
    control = disclosure.locator("summary")
    cue = page.get_by_text("Wide lower margin", exact=True)
    if not cue.is_visible():
        activate(control)
    activate(control)
    closed = not cue.is_visible()
    activate(control)
    height = control.bounding_box()["height"]
    if not phone:
        control.press("Space")
        closed = closed and not cue.is_visible()
        control.press("Space")
    cue.evaluate("e => e.scrollIntoView({block:'center'})")
    strength = disclosure.get_by_text("weak", exact=True)
    step(
        "06-evidence",
        closed
        and cue.is_visible()
        and height >= 44
        and strength.is_visible()
        and disclosure.evaluate("e=>e.open")
        and cue.evaluate("e=>e.getBoundingClientRect().bottom < innerHeight"),
        height=height,
        strength=strength.inner_text(),
    )

    for number in (62, 63, 64):
        visit(f"/photo/{photo_id(number)}")
        if page.get_by_test_id("photo-date-badge-section").count():
            page.get_by_test_id("photo-date-badge-section").evaluate("s => s.scrollIntoView({block:'center'})")
        text = date_text()
        badge = page.get_by_test_id("photo-date-badge")
        title = badge.inner_text() if badge.count() else ""
        overlay = page.get_by_test_id("photo-overlay-date")
        over = overlay.inner_text() if overlay.count() else ""
        if number == 62:
            valid = "June 1924" in title and "1924" in over and "2019-08-11" in text and "1932" in text
        elif number == 63:
            valid = "Date unknown" in title and "2013-11-09" in text and "2013" not in title + over
        else:
            valid = "1916–1920" in title and "1918" not in over + title
        step(f"07-date-{number}", valid, observed=text, overlay=over)

    page.goto(collection_url)
    navigate(page.get_by_role("link", name=re.compile("View on Timeline")))
    sentinel = page.locator("#timeline-lazy-sentinel")
    if sentinel.count():
        sentinel.scroll_into_view_if_needed()
    target = page.locator(f'a[href="{photo_path(61)}"]').first
    target.wait_for()
    target.scroll_into_view_if_needed()
    links = card_links()
    step(
        "08-timeline",
        photo_path(61) in links
        and photo_path(63) not in links
        and all(link.startswith(ARCHIVE + "/") for link in links),
        cards=links,
    )
    page.get_by_test_id("timeline-entry").first.evaluate("e => e.scrollIntoView({block:'center'})")
    labels = page.get_by_test_id("timeline-entry").all_inner_texts()
    step(
        "08-order",
        links[-3:] == [photo_path(n) for n in (64, 62, 61)]
        and len(links) == 23
        and any("June 1924" in label for label in labels)
        and any("1916–1920" in label for label in labels)
        and any("1932–1941" in label for label in labels),
        observed=labels,
    )
    from playwright.sync_api import TimeoutError as PlaywrightTimeout

    blocker = ""
    try:
        navigate(target.locator("img") if phone else target)
    except PlaywrightTimeout as error:
        blocker = str(error)[:1800]
    step("09-from-timeline", page.url == ORIGIN + photo_path(61), blocker=blocker)

    visit("/timeline?context=off&start=1924&end=1924")
    step(
        "09-filter",
        card_links() == [photo_path(62)]
        and "June 1924" in page.inner_text("body")
        and "1 photo in this period" in page.inner_text("body"),
        cards=card_links(),
    )

    for query, expected in (("Ivory disk", [photo_path(61)]), ("zzqxv", [])):
        visit("/photos?media_filter=front_only")
        box = page.get_by_test_id("photo-search")
        box.fill(query)
        with page.expect_navigation(wait_until="load"):
            box.press("Enter")
        parsed = urlparse(page.url)
        params = parse_qs(parsed.query)
        valid = parsed.path == ARCHIVE + "/photos" and params.get("search_q") == [query]
        valid = valid and params.get("media_filter") == ["front_only"] and card_links() == expected
        step(
            "10-search" if expected else "11-empty",
            valid and (expected or "No photos match" in page.inner_text("body")),
            cards=card_links(),
        )

    step("11-no-decades", not page.get_by_test_id("decade-pill").count())
    clear = page.get_by_role("link", name="Clear filters")
    if clear.count():
        navigate(clear)
    step("11-recover", page.url == ORIGIN + ARCHIVE + "/photos" and len(card_links()) > 2)

    chips = page.get_by_test_id("decade-pill").all_inner_texts()
    step("11-decades", chips == ["1900s (20)", "1910s (1)", "1920s (1)", "1930s (1)"], chips=chips)

    visit("/photos?search_q=panel&decade=1930")
    page.get_by_test_id("photo-search").fill("Ivory disk")
    with page.expect_navigation(wait_until="load"):
        page.locator('select[name="media_filter"]').select_option("front_only")
    parsed = urlparse(page.url)
    params = parse_qs(parsed.query)
    step(
        "12-pending-search",
        parsed.path == ARCHIVE + "/photos"
        and params.get("search_q") == ["Ivory disk"]
        and params.get("decade") == ["1930"]
        and params.get("media_filter") == ["front_only"]
        and card_links() == [photo_path(61)],
        cards=card_links(),
    )

    for key, value in (("filter_collection", "Test Prints"), ("sort_by", "oldest"), ("media_filter", "front_only")):
        visit("/photos?search_q=Ivory%20disk")
        with page.expect_navigation(wait_until="load"):
            page.locator(f'select:has(option[value="{value}"])').select_option(value)
        params = parse_qs(urlparse(page.url).query)
        step("12-" + key, params.get(key) == [value] and card_links() == [photo_path(61)], cards=card_links())

    visit("/photos?decade=1930")
    navigate(page.get_by_role("link", name="All", exact=True).first)
    step("13-clear-decade", "decade" not in parse_qs(urlparse(page.url).query) and len(card_links()) > 2)

    visit("/photos?search_q=panel")

    def order(numbers):
        expected = [photo_path(n) for n in numbers]
        seen = page.locator("#photo-grid > a").evaluate_all(
            """els => els.map(e => ({url:e.getAttribute("href"), rect:e.getBoundingClientRect()}))
            .sort((a,b) => a.rect.top - b.rect.top || a.rect.left - b.rect.left).map(e => e.url)"""
        )
        return card_links() == seen == expected

    for key, value, numbers in (
        ("filter_collection", "Test Prints", [61, 62, 64, 63, 65]),
        ("media_filter", "front_only", [61, 62, 64, 63]),
        ("sort_by", "oldest", [64, 62, 61, 63]),
    ):
        with page.expect_navigation(wait_until="load"):
            page.locator(f'select:has(option[value="{value}"])').select_option(value)
        params = parse_qs(urlparse(page.url).query)
        step(
            "14-chain-" + key,
            order(numbers) and params.get(key) == [value] and params.get("search_q") == ["panel"],
            cards=card_links(),
        )

    undated = page.locator(f'a[href="{photo_path(63)}"]').get_by_test_id("date-badge")
    step("14-no-file-date", order([64, 62, 61, 63]) and undated.count() == 0)
    for decade, number, caption in ((1910, 64, "1916–1920"), (1920, 62, "June 1924"), (1930, 61, "1936")):
        chip = page.get_by_role("link", name=f"{decade}s (1)", exact=True)
        if chip.count():
            navigate(chip)
        badge = page.get_by_test_id("date-badge")
        captions = badge.all_inner_texts()
        if badge.count():
            badge.first.evaluate("e=>e.scrollIntoView({block:'center'})")
        step(
            f"15-{decade}",
            order([number]) and len(captions) == 1 and caption in captions[0],
            cards=card_links(),
            captions=captions,
        )
    navigate(page.get_by_role("link", name="All", exact=True).first)
    params = parse_qs(urlparse(page.url).query)
    step(
        "16-chain-recover",
        order([64, 62, 61, 63])
        and params
        == {
            "filter_collection": ["Test Prints"],
            "media_filter": ["front_only"],
            "sort_by": ["oldest"],
            "search_q": ["panel"],
        },
        cards=card_links(),
    )


def main():
    from playwright.sync_api import sync_playwright

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--assets", required=True, type=Path)
    ap.add_argument("--fetch-assets", action="store_true")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    assets = load_assets(args.assets, args.fetch_assets)
    args.out.mkdir(parents=True, exist_ok=False)
    report = {"assets": {k: hashlib.sha256(v[1]).hexdigest() for k, v in assets.items()}, "runs": []}
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--host-resolver-rules=MAP * ~NOTFOUND", "--disable-background-networking"])
        report["engine"] = browser.version
        with visitor() as client:
            for device in ("desktop", "mobile"):
                phone = device == "mobile"
                options = (
                    {k: v for k, v in p.devices["iPhone 13"].items() if k != "default_browser_type"}
                    if phone
                    else {"viewport": {"width": 1440, "height": 900}}
                )
                context = browser.new_context(**options, service_workers="block", reduced_motion="reduce")
                issues, steps = [], []
                context.route("**/*", routing(client, assets, issues))
                page = context.new_page()
                page.set_default_timeout(6000)
                page.on("pageerror", lambda exc: issues.append(str(exc)[:140]))
                folder = args.out / device
                folder.mkdir()
                try:
                    journey(page, folder, phone, steps)
                except Exception as exc:
                    page.screenshot(path=folder / "error.png", scale="css")
                    issues.append(str(exc)[:300])
                report["runs"].append(
                    {
                        "device": device,
                        "size": page.viewport_size,
                        "steps": steps,
                        "issues": issues,
                        "ok": bool(steps) and all(s["ok"] for s in steps) and not issues,
                    }
                )
                context.close()
        browser.close()
    (args.out / "journey.json").write_text(json.dumps(report, indent=2))
    for run in report["runs"]:
        print(
            run["device"],
            len(run["steps"]),
            "steps. Failed",
            [s["name"] for s in run["steps"] if not s["ok"]],
            run["issues"],
        )
    return 0 if all(run["ok"] for run in report["runs"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
