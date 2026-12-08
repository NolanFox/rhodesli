#!/usr/bin/env python3
"""Bounded, read-only UX diagnostic for a LOCAL Rhodesli instance (photo-intel 2026-12-08).

Headless Playwright (Chromium desktop + Chromium iPhone 13 emulation), so it never
touches anyone's interactive browser. Visits read-only pages, measures shared
failure signals and checks same-origin links. Never follows mutating routes.

Intended as the executable acceptance baseline for the UX overhaul: rerun it
after changes and compare the JSON.

  python scripts/ux_diagnostic.py --base http://127.0.0.1:5099 --out ux.json --shots DIR
"""

from __future__ import annotations

import argparse
import json
import re
import time
from urllib.parse import urljoin, urlparse

CDN_HOSTS = ("cdn.jsdelivr.net", "cdn.tailwindcss.com", "unpkg.com", "d3js.org", "fonts.googleapis.com", "fonts.gstatic.com")
MUTATING = re.compile(r"confirm|reject|skip|reset|logout|delete|merge|upload|download|approve|undo|/auth/|login|signup|create-archive", re.I)

PAGE_PROBE_JS = """
() => {
  const vw = window.innerWidth;
  const vis = el => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const side = [...document.querySelectorAll('[id*=sidebar i],[class*=sidebar i],aside,nav')].filter(vis)
    .map(el => { const r = el.getBoundingClientRect(); return {tag: el.tagName, id: el.id, cls: String(el.className).slice(0,60),
      widthFrac: +(Math.min(r.width, vw) / vw).toFixed(2), left: Math.round(r.left)}; });
  const targets = [...document.querySelectorAll('a,button,input,select,[role=button]')].filter(vis);
  const small = targets.filter(el => { const r = el.getBoundingClientRect(); return r.height < 32 || r.width < 32; });
  const imgs = [...document.images];
  return {
    title: document.title,
    overflowX: document.documentElement.scrollWidth > vw + 1,
    scrollWidth: document.documentElement.scrollWidth, innerWidth: vw,
    sidebarLike: side.slice(0, 6),
    tapTargets: targets.length, smallTapTargets: small.length,
    smallExamples: small.slice(0, 5).map(el => (el.innerText || el.getAttribute('aria-label') || el.tagName).trim().slice(0, 40)),
    images: imgs.length, brokenImages: imgs.filter(i => i.complete && i.naturalWidth === 0).length,
    links: [...document.querySelectorAll('a[href]')].map(a => a.getAttribute('href')),
    searchInputs: document.querySelectorAll('input[type=search],input[name=q],input[name*=search i]').length,
  };
}
"""


def discover_ids(page, base):
    """Pull one real person, photo and collection URL from list pages."""
    found = {}
    for list_path, pat, key in (("/people", r"/person/[^\"'?#/]+$", "person"), ("/photos", r"/photo/[^\"'?#/]+$", "photo"),
                                ("/collections", r"/collection/[^\"'?#/]+$", "collection")):
        try:
            page.goto(urljoin(base, list_path.lstrip("/")), wait_until="domcontentloaded", timeout=30000)
            hrefs = page.eval_on_selector_all("a[href]", "els => els.map(e => e.getAttribute('href'))")
            for h in hrefs:
                if h and re.search(pat, h):
                    found[key] = h
                    break
        except Exception as exc:  # noqa: BLE001
            found[key + "_error"] = str(exc)[:120]
    return found


def main() -> None:
    from playwright.sync_api import sync_playwright

    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:5099")
    ap.add_argument("--out", required=True)
    ap.add_argument("--shots")
    ap.add_argument("--max-links", type=int, default=200)
    ap.add_argument("--allow-remote", action="store_true", help="permit a non-loopback base (e.g. a staging host)")
    ap.add_argument("--allow-cdn", action="store_true",
                    help="let the page load its own static CDN dependencies (Tailwind, htmx, fonts, d3, leaflet) "
                         "so layout and interactions are faithful; GET-only, hosts listed in CDN_HOSTS")
    ap.add_argument("--paths", help="comma-separated paths to visit instead of the default list")
    args = ap.parse_args()
    base = args.base.rstrip("/") + "/"
    host = urlparse(base).hostname or ""
    if host not in ("127.0.0.1", "localhost", "::1") and not args.allow_remote:
        raise SystemExit(f"refusing non-loopback base {base}; pass --allow-remote deliberately")
    origin = f"{urlparse(base).scheme}://{urlparse(base).netloc}"

    report = {"base": base, "pages": [], "links": {}, "search": []}
    with sync_playwright() as p:
        desktop = p.chromium.launch()
        # iPhone 13 emulation on Chromium (viewport, UA, touch, DPR); WebKit build not installed here.
        mobile_engine = desktop
        dctx = desktop.new_context(viewport={"width": 1440, "height": 900})
        mctx = desktop.new_context(**{k: v for k, v in p.devices["iPhone 13"].items() if k != "default_browser_type"})
        blocked = []

        def same_origin_only(route):
            req_host = urlparse(route.request.url).hostname or ""
            if route.request.url.startswith(origin) or route.request.url.startswith("data:"):
                route.continue_()
            elif args.allow_cdn and route.request.method == "GET" and req_host in CDN_HOSTS:
                route.continue_()
            else:
                blocked.append(route.request.url[:100])
                route.abort()

        for ctx in (dctx, mctx):
            ctx.route("**/*", same_origin_only)
        probe = dctx.new_page()
        ids = discover_ids(probe, base)
        report["discovered"] = ids
        paths = ["/", "/people", "/photos", "/collections", "/timeline", "/map", "/tree", "/events", "/tools",
                 "/tools/search", "/compare", "/discoveries", "/about", "/help", "/c/fox-family", "/c/rhodes"]
        paths += [ids[k] for k in ("person", "photo", "collection") if k in ids]
        if args.paths:
            paths = [x.strip() for x in args.paths.split(",") if x.strip()]
        # Community-scoped surfaces (both archives), the routes real visitors land on.
        for slug in (() if args.paths else ("rhodes", "fox-family")):
            paths += [f"/c/{slug}/{sub}" for sub in ("people", "photos", "collections", "timeline")]
            cids = discover_ids(probe, base + f"c/{slug}/")
            paths += [cids[k] for k in ("person", "photo", "collection") if k in cids and cids[k] not in paths]
        all_links = set()
        for label, ctx in (("desktop", dctx), ("iphone13", mctx)):
            page = ctx.new_page()
            for path in paths:
                console, errors = [], []
                on_console = lambda m, c=console: c.append(m.text[:160]) if m.type == "error" else None  # noqa: E731
                on_error = lambda e, c=errors: c.append(str(e)[:160])  # noqa: E731
                page.on("console", on_console)
                page.on("pageerror", on_error)
                t0 = time.time()
                rec = {"viewport": label, "path": path}
                try:
                    resp = page.goto(urljoin(base, path.lstrip("/")), wait_until="networkidle", timeout=45000)
                    rec["status"] = resp.status if resp else None
                    rec["load_s"] = round(time.time() - t0, 2)
                    rec.update(page.evaluate(PAGE_PROBE_JS))
                    if args.shots:
                        safe = re.sub(r"[^a-z0-9]+", "_", path.lower()).strip("_") or "home"
                        page.screenshot(path=f"{args.shots}/{label}_{safe}.png", full_page=False)
                except Exception as exc:  # noqa: BLE001
                    rec["error"] = str(exc)[:200]
                rec["consoleErrors"], rec["pageErrors"] = console[:5], errors[:5]
                links = rec.pop("links", []) or []
                for h in links:
                    absu = urljoin(urljoin(base, path.lstrip("/")), h)
                    if urlparse(absu).netloc == urlparse(base).netloc and not MUTATING.search(absu) and not absu.startswith("javascript"):
                        all_links.add(absu.split("#")[0])
                page.remove_listener("console", on_console)
                page.remove_listener("pageerror", on_error)
                report["pages"].append(rec)
            page.close()
        req = dctx.request
        for url in sorted(all_links)[: args.max_links]:
            try:
                r = req.get(url, timeout=20000, max_redirects=0)
                report["links"][url] = r.status
            except Exception as exc:  # noqa: BLE001
                report["links"][url] = f"error: {str(exc)[:80]}"
        report["links_total_unique"] = len(all_links)
        for q in ("Capeluto", "Fox", "Rhodes", "capelluto", "Leon"):
            for path in (f"/tools/search?q={q}", f"/people?q={q}", f"/search?q={q}"):
                try:
                    r = req.get(urljoin(base, path.lstrip("/")), timeout=20000, max_redirects=0)
                    body = r.text()
                    report["search"].append({"path": path, "status": r.status, "person_links": len(set(re.findall(r'/person/[A-Za-z0-9-]+', body)))})
                except Exception as exc:  # noqa: BLE001
                    report["search"].append({"path": path, "error": str(exc)[:80]})
        desktop.close()
    report["blocked_third_party_requests"] = sorted(set(blocked))[:50]
    bad = {u: s for u, s in report["links"].items() if not (isinstance(s, int) and s < 400)}
    report["summary"] = {
        "pages": len(report["pages"]),
        "non_200_pages": [(r["viewport"], r["path"], r.get("status"), r.get("error", "")[:60]) for r in report["pages"] if r.get("status") != 200],
        "mobile_overflow_pages": [r["path"] for r in report["pages"] if r["viewport"] == "iphone13" and r.get("overflowX")],
        "pages_with_console_errors": [(r["viewport"], r["path"], len(r["consoleErrors"]) + len(r["pageErrors"])) for r in report["pages"] if r["consoleErrors"] or r["pageErrors"]],
        "broken_links": bad, "links_checked": len(report["links"]),
        "mobile_small_tap_targets_median": sorted([r.get("smallTapTargets", 0) for r in report["pages"] if r["viewport"] == "iphone13"])[len([1 for r in report["pages"] if r["viewport"] == "iphone13"]) // 2],
    }
    open(args.out, "w").write(json.dumps(report, indent=2))
    print(json.dumps(report["summary"], indent=1)[:4000])


if __name__ == "__main__":
    main()
