"""Offline independent UX acceptance. Copy into tests/ at the checkout under review.
Run as a module with --legacy BASE ... for legacy AST inventory. Otherwise set
UX_ASSETS to the existing journey cache, UX_OUT to a review evidence directory,
optionally UX_CONTROL to a Git ref, and use pytest --noconftest -q -s on this file
in a fresh process. No application startup or network. Fixtures are synthetic.
"""

import ast
from collections import Counter
import importlib.abc
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from unittest.mock import patch
from urllib.parse import parse_qs, urljoin, urlsplit

import pytest
from bs4 import BeautifulSoup

ROOT = Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True).strip())


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True)


def assertions(source):
    checks, names = Counter(), []

    class Visitor(ast.NodeVisitor):
        def scoped(self, node):
            names.append(node.name)
            self.generic_visit(node)
            names.pop()

        visit_FunctionDef = visit_AsyncFunctionDef = visit_ClassDef = scoped

        def record(self, node):
            checks[(".".join(names), ast.dump(node, include_attributes=False), ast.unparse(node))] += 1

        def visit_Assert(self, node):
            self.record(node)

        def visit_Call(self, node):
            if isinstance(node.func, ast.Attribute) and node.func.attr.startswith("assert"):
                self.record(node)
            self.generic_visit(node)

    Visitor().visit(ast.parse(source))
    return checks


def integrity(base):
    files = git("diff", "--name-only", "--diff-filter=M", base, "HEAD", "--", "tests", "rhodesli_ml/tests").splitlines()
    for path in files:
        if not path.endswith(".py"):
            continue
        old, new = [assertions(git("show", rev + ":" + path)) for rev in (base, "HEAD")]
        print(base, path, "original/current/retained", old.total(), new.total(), (old & new).total())
        for sign, diff in [("-", old - new), ("+", new - old)]:
            for method, _, text in diff.elements():
                print(sign, method, text)
        print(git("diff", "-U2", base, "HEAD", "--", path))


if __name__ == "__main__":
    assert sys.argv[1] == "--legacy" and sys.argv[2:]
    for revision in sys.argv[2:]:
        integrity(revision)
    raise SystemExit


def control(ref):
    """Load the older app modules in memory without editing or switching the checkout."""
    paths = git("diff", "--name-only", ref, "HEAD", "--", "app", "core").splitlines()
    sources = {p[:-3].replace("/", "."): (p, git("show", ref + ":" + p)) for p in paths if p.endswith(".py")}
    assert not set(sources).intersection(sys.modules)

    class Loader(importlib.abc.MetaPathFinder, importlib.abc.Loader):
        def find_spec(self, fullname, path=None, target=None):
            if fullname in sources:
                return importlib.util.spec_from_loader(fullname, self)

        def exec_module(self, module):
            p, src = sources[module.__name__]
            print("CONTROL", ref, p)
            module.__file__ = str(ROOT / p)
            exec(compile(src, ref + ":" + p, "exec"), module.__dict__)

    sys.meta_path.insert(0, Loader())


if os.getenv("UX_CONTROL"):
    control(os.environ["UX_CONTROL"])

from scripts import ux_date_fixture as fx
from scripts.ux_date_fixture import photo_id as pid
from scripts.ux_date_journey import ARCHIVE as ARC, ORIGIN, load_assets, routing
from scripts.build_local_fixture import build

OUT = Path(os.environ["UX_OUT"]).resolve()
CACHE = Path(os.environ["UX_ASSETS"]).resolve()
OUT.mkdir(parents=True, exist_ok=True)
HX = {"HX-Request": "true"}
PRINT = "/photo/" + pid(61)
PERSON = "/person/pilot"
ALT = "inbox_alternate"
ONLY = "inbox_only"
FULL = "/timeline?context=off"
MORE = "/api/timeline/more?offset=0&context=off"
STOCK = fx.populate


def extended(home):
    data, photos, tables = STOCK(home)

    def read(name):
        return json.loads((data / (name + ".json")).read_text())

    index, labels, docs = read("photo_index"), read("date_labels"), read("photo_search_index")
    rows = index["photos"]
    face = "inbox_synthetic_1"
    index["face_to_photo"][face] = pid(61)
    rows[pid(61)]["face_ids"] = [face]
    ident = dict(
        identity_id="pilot",
        name="Test Pilot",
        state="CONFIRMED",
        anchor_ids=[face],
        candidate_ids=[],
        negative_ids=[],
        version_id=1,
        metadata={"birth_year": 1895},
    )
    ids = read("identities")
    ids["identities"]["pilot"] = ident
    first = next(row for row in labels["labels"] if row["photo_id"] == pid(61))
    first.pop("confidence")
    first.update(controlled_tags=["wide_frame"], source="human")
    labels["labels"].append(
        dict(
            photo_id=pid(66),
            date_estimation=dict(best_year_estimate=1944, estimated_decade=1940, probable_range=[1940, 1949]),
        )
    )
    rows[pid(67)].update(date_taken="before 1910", date_taken_source="human")
    rows[pid(68)].update(date_taken="1890s", date_taken_source="human")
    rows[pid(69)].update(date_taken="May 1906", date_taken_source="human")
    rows[ALT] = dict(rows[pid(70)])
    rows[ONLY] = rows.pop(pid(71))
    # No index row for a dated print or for a print with only a label.
    docs["documents"] = [d for d in docs["documents"] if d["photo_id"] not in (pid(69), pid(66))]
    for d in docs["documents"]:
        if d["photo_id"] in (pid(70), pid(71), pid(72), pid(73)):
            d.update(best_year_estimate=1936, estimated_decade=1930)
        if d["photo_id"] == pid(71):
            d["photo_id"] = ONLY
    docs["documents"] += [
        dict(photo_id=ALT, best_year_estimate=1936),
        dict(photo_id=pid(70), best_year_estimate=1936),
        dict(photo_id=pid(73), best_year_estimate=1957),
    ]
    for name, obj in [
        ("photo_index", index),
        ("identities", ids),
        ("date_labels", labels),
        ("photo_search_index", docs),
    ]:
        (data / (name + ".json")).write_text(json.dumps(obj))
    db = build(data, {"Test Prints"})
    # Make both documentary values and a scalar sort key available in the
    # synthetic tables. The nested-only label deliberately lacks a scalar.
    for photo in db["photos"]:
        photo.update(rows[photo["photo_id"]])
    for row in db["date_labels"]:
        row.update(row["data"])
    db["date_labels"].append(dict(photo_id=pid(64), best_year_estimate=1918, data={"best_year_estimate": 1918}))
    next(r for r in db["date_labels"] if r["photo_id"] == pid(62))["best_year_estimate"] = 1924
    for name, values in db.items():
        (tables / (name + ".json")).write_text(json.dumps(values))
    return data, photos, tables


@pytest.fixture(scope="module")
def engine():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--host-resolver-rules=MAP * ~NOTFOUND", "--disable-background-networking"])
        yield browser
        browser.close()


@pytest.fixture(scope="module")
def client(engine):
    with patch.object(fx, "populate", extended), fx.visitor() as c:
        yield c


def soup(resp):
    assert resp.status_code == 200, (str(resp.url), resp.status_code, resp.text[:120])
    return BeautifulSoup(resp.text, "html.parser")


def fetch(c, path):
    return soup(c.get(ARC + path, headers=HX if "/api/" in path or "/partial" in path else {}))


def text(tag):
    return " ".join(tag.stripped_strings) if tag else ""


def search(c, query):
    return soup(c.post(ARC + "/tools/search", data={"q": query}, headers={**HX, "Origin": ORIGIN}))


def keys(page):
    return [urlsplit(a["href"]).path.rsplit("/", 1)[-1] for a in page.select('a[href*="/photo/"]')]


def test_timeline_sequence(client):
    first = fetch(client, FULL)
    more = first.select_one("#timeline-lazy-sentinel")
    assert more and more["hx-get"].startswith(ARC + "/api/timeline/more")
    tail = soup(client.get(more["hx-get"], headers=HX))
    all_at_once = fetch(client, MORE)
    seq = keys(first) + keys(tail)
    years = {
        **dict.fromkeys(range(1, 21), 1905),
        61: 1936,
        62: 1924,
        64: 1918,
        66: 1944,
        67: 1910,
        68: 1895,
        69: 1906,
        70: 1936,
        71: 1936,
        72: 1936,
        73: 1957,
    }
    expected = {pid(k): v for k, v in years.items()}
    print(
        "timeline",
        len(keys(first)),
        len(keys(tail)),
        "total/unique",
        len(seq),
        len(set(seq)),
        "missing",
        set(expected) - set(seq),
        "unexpected",
        set(seq) - set(expected),
    )
    assert seq == keys(all_at_once)
    assert Counter(seq) == Counter(expected.keys())
    assert [expected[k] for k in seq] == sorted(expected.values())


@pytest.mark.parametrize("url", [FULL, MORE])
@pytest.mark.parametrize("n,year", [(69, 1906), (66, 1944), (70, 1936), (71, 1936), (73, 1957)])
def test_single_timeline(client, url, n, year):
    page = fetch(client, f"{url}&start={year}&end={year}&collection=Test%20Prints")
    assert keys(page).count(pid(n)) == 1, keys(page)
    if n == 73:
        assert pid(n) not in keys(fetch(client, url + "&start=1936&end=1936"))


@pytest.mark.parametrize(
    "n,caption",
    [
        (63, "Date unknown"),
        (64, "1916–1920"),
        (62, "June 1924"),
        (67, "before 1910"),
        (68, "1890s"),
        (66, "1944"),
        (72, "1936"),
        (71, "1936"),
        (73, "1957"),
    ],
)
def test_print_date(client, n, caption):
    page = fetch(client, "/photo/" + pid(n))
    badge = text(page.select_one('[data-testid="photo-date-badge-section"]'))
    print("print", n, badge)
    assert caption in badge
    if n == 63:
        assert "File timestamp" in badge and "2013" not in text(page.select_one('[data-testid="photo-date-badge"]'))
    if n == 62:
        assert "2019-08-11" in badge and "File timestamp" in badge


@pytest.mark.parametrize(
    "n,caption",
    [(66, "1944"), (62, "June 1924"), (64, "1916–1920"), (67, "before 1910"), (71, "1936"), (72, "1936"), (73, "1957")],
)
def test_estimate_date(client, n, caption):
    page = fetch(client, "/tools/estimate?photo=" + pid(n))
    result = text(page.select_one("main"))
    print("estimate", n, result[:720])
    assert caption in result
    if n == 66:
        assert "1940–1949" in result
    if n == 62:
        assert "Based on visual analysis" not in result and "How we estimated this" not in result


@pytest.mark.parametrize(
    "n,caption,decade",
    [(66, "1944", 1940), (62, "June 1924", 1920), (64, "1916–1920", 1910), (71, "1936", 1930), (73, "1957", 1950)],
)
def test_grid_caption(client, n, caption, decade):
    page = fetch(client, f"/photos?decade={decade}")
    link = page.select_one(f'a[href$="/photo/{pid(n)}"]')
    print("grid", n, text(link))
    assert link and caption in text(link)


@pytest.mark.parametrize("n,year,caption", [(66, 1944, "1944"), (62, 1924, "June 1924"), (64, 1918, "1916–1920")])
def test_result_date(client, n, year, caption):
    rendered = search(client, f"Photos from the {year // 10 * 10}s")
    print("search", n, text(rendered))
    card = rendered.select_one(f'a[href$="/photo/{pid(n)}"]')
    assert card and caption in text(card) and f"~{year}" not in text(card)


@pytest.mark.parametrize(
    "n,caption,year", [(62, "June 1924", 1924), (64, "1916–1920", 1918), (66, "Estimated · c. 1944 · 1940–1949", 1944)]
)
def test_supplied_caption(client, n, caption, year):
    from app.tools_routes import _render_search_results
    from fasthtml.common import to_xml

    h = to_xml(
        _render_search_results(
            dict(result_type="photos", items=[dict(photo_id=pid(n), date_label=caption, date_estimate=year)]), ""
        )
    )
    assert caption in h and f"~{year}" not in h


def test_no_invented_confidence(client):
    paths = [
        PRINT,
        PRINT + "/partial",
        "/api" + PRINT + "/ai-sections",
        FULL + "&start=1936&end=1936",
        MORE + "&start=1936&end=1936",
        "/tools/estimate?photo=" + pid(61),
    ]
    snapshots = []
    for path in paths:
        page = fetch(client, path)
        body = text(page)
        snapshots.append((path, "1932–1941" in body, re.findall(r"(?i)\b(medium|moderate|low confidence)\b", body)))
    print("confidence", snapshots)
    assert all(rng and not labels for _, rng, labels in snapshots)


@pytest.mark.parametrize(
    "count,photos,people", [(0, "photos", "people"), (1, "photo", "person"), (2, "photos", "people")]
)
def test_counts(client, count, photos, people):
    from app.nl_query_executor import _execute_aggregate, _execute_person_search, _execute_photo_filter
    from app.fixture_supabase import FixtureClient
    from app.tools_routes import _render_search_results
    from fasthtml.common import to_xml
    from app import main
    from app.supabase_data import get_supabase_client

    db = get_supabase_client()
    assert isinstance(db, FixtureClient)
    identities = [dict(identity_id=f"pilot-{n}", name="Test Pilot", state="CONFIRMED") for n in range(count)]
    prints = [dict(photo_id=pid(n + 1)) for n in range(count)]
    with patch.object(db.store, "rows", side_effect=lambda t: identities if t == "identities" else prints):
        result = _execute_aggregate({}, db)
        assert f"{count} {photos} and {count} identified {people}" in result["message"]
        assert (
            f"Found {count} {people} matching" in _execute_person_search({"entities": {"name": "Pilot"}}, db)["message"]
        )
        assert f"Found {count} {photos}" in _execute_photo_filter({}, db)["message"]
        cards = BeautifulSoup(to_xml(_render_search_results(result, "")), "html.parser")
        assert [text(x).lower() for x in cards.select(".grid p:last-child")] == [photos, people]
    docs = [dict(photo_id=pid(n + 1), best_year_estimate=1904) for n in range(count)]
    with (
        patch.object(main, "_load_search_index", return_value=docs),
        patch.object(main, "_load_date_labels", return_value={}),
    ):
        page = fetch(client, FULL + "&start=1904&end=1904")
        assert f"{count} {photos} in this period" in text(page)


@pytest.mark.parametrize("path", [PERSON, PERSON + "/photos", "/tools/search"])
def test_archive_brand(client, path):
    page = fetch(client, path)
    name = "Fox Family Archive"
    assert name in text(page.nav) and name in text(page.title)
    assert "Jews of Rhodes" not in str(page)
    if path.startswith("/person"):
        titles = [x["data-share-title"] for x in page.select("[data-share-title]")]
        print("share", titles)
        assert titles and any(name in t for t in titles)
    else:
        assert [text(b) for b in page.select('button[onclick*="requestSubmit"]')] == [
            "Photos from the 1940s",
            "Wedding photos",
            "How many photos are in the archive?",
        ]
        assert "Nace Capeluto" not in str(page) and "Photos from Rhodes" not in str(page)
        from app.nl_query_executor import _execute_unknown

        assert not re.search("Nace|Rhodes", _execute_unknown({})["message"])


@pytest.mark.parametrize("part", ["", "/partial"])
def test_correct_and_share(client, part):
    page = fetch(client, PRINT + part)
    expected = ARC + "/api" + PRINT + "/correct-date"
    form = page.select_one('form[action$="/correct-date"]')
    share = page.select_one("[data-share-url]")
    print("print URLs", part, share and share["data-share-url"], form and form["action"], form and form["hx-post"])
    assert form and form["action"] == form["hx-post"] == expected
    assert share and urlsplit(share["data-share-url"]).path == ARC + PRINT
    assert client.get(share["data-share-url"]).status_code == 200
    if part:
        assert page.select_one(f'a[href="{ARC + PRINT}"]')
    assert page.select_one(f'[hx-get="{ARC}/api{PRINT}/ai-sections"]')
    assert page.select_one(f'a[href="{ARC}/photos?tag=wide_frame"]')


PAGES = {
    "home": "/",
    "photos": "/photos",
    "filtered": "/photos?decade=1930&sort_by=oldest",
    "empty": "/photos?search_q=nomatchxyz",
    "collections": "/collections",
    "collection": "/collection/test-prints",
    "print": PRINT,
    "person": PERSON,
    "gallery": PERSON + "/photos",
    "timeline": FULL,
    "one": FULL + "&person=pilot",
    "tools": "/tools",
    "choose": "/tools/estimate",
    "estimate": "/tools/estimate?photo=" + pid(61),
    "fallback": "/tools/estimate?photo=" + pid(66),
    "search": "/tools/search?q=paper%20%26%20ink",
}
FRAGMENTS = {
    "modal": PRINT + "/partial",
    "refresh": "/api" + PRINT + "/ai-sections",
    "lazy": MORE,
    "grid-more": "/api/photos/more?page=2",
    "selector": "/api/estimate/photos?page=1",
    "collection-more": "/collection/test-prints?page=2&partial=1",
    "gallery-more": "/api" + PERSON + "/gallery?view=photos",
}


def emitted(dom, path):
    for tag in dom.find_all(True):
        for attr in [
            "href",
            "action",
            "formaction",
            "hx-get",
            "hx-post",
            "hx-put",
            "hx-patch",
            "hx-delete",
            "hx-push-url",
            "hx-replace-url",
            "data-share-url",
            "data-nav-url",
            "data-url",
            "data-href",
            "onchange",
            "onclick",
            "content",
        ]:
            if attr not in tag.attrs:
                continue
            if attr == "content" and tag.get("property") != "og:url":
                continue
            if tag.name == "link" and "canonical" not in tag.get("rel", []):
                continue
            value = tag[attr]
            if attr.startswith("on"):
                match = re.search(r"""(?:location(?:\.href)?\s*=\s*|open\()['"](/[^'"]*)""", value)
                if not match:
                    continue
                value = match[1]
            if value in ("false", "true") or value.startswith(("#", "mailto:", "tel:", "javascript:")):
                continue
            target = urlsplit(urljoin(ORIGIN + ARC + path, value))
            if target.hostname and target.hostname not in ("localhost", "127.0.0.1"):
                continue
            yield dict(
                tag=tag.name,
                attr=attr,
                caption=text(tag)[:45],
                value=value,
                scoped=target.path == ARC or target.path.startswith(ARC + "/"),
            )


def record_links(label, page, path):
    links = list(emitted(page, path))
    (OUT / (label + "-urls.json")).write_text(json.dumps(links, indent=2))
    bad = sorted(set((r["attr"], r["value"]) for r in links if not r["scoped"]))
    print("LINKS", label, len(links), "unprefixed", bad)
    return bad


def test_all_emitted_links(client):
    failures = {}
    for name, path in {**PAGES, **FRAGMENTS}.items():
        resp = client.get(ARC + path, headers=HX if name in FRAGMENTS else {})
        if resp.status_code != 200:
            failures[name] = resp.status_code
            continue
        bad = record_links(name, soup(resp), path)
        if bad:
            failures[name] = bad
    for query in ["Photos from the 1920s", "Test Pilot", "How many photos are in the archive?"]:
        rendered = search(client, query)
        bad = record_links("results-" + query.split()[0], rendered, "/tools/search")
        if bad or (not rendered.select("a") and not query.startswith("How")):
            failures[query] = bad or text(rendered)
    assert not failures, failures


def test_estimator_redirect(client):
    page = fetch(client, PAGES["estimate"])
    selector = page.select_one('a[href*="estimate?photo="]')
    assert selector and selector["href"].startswith(ARC + "/")
    result = client.get(selector["href"])
    print("selector", selector["href"], result.status_code, result.headers.get("location"))
    assert result.status_code == 200 or urlsplit(result.headers["location"]).path.startswith(ARC + "/")


def test_canonicals(client):
    bad = []
    for name, path in PAGES.items():
        response = client.get(ARC + path)
        html = soup(response)
        links = [urlsplit(a["href"]) for a in html.select('link[rel="canonical"]')]
        expected = urlsplit(ARC + path)
        print("canonical", name, [link.geturl() for link in links])
        if len(links) != 1 or links[0].path != expected.path or parse_qs(links[0].query) != parse_qs(expected.query):
            bad.append((name, links, expected))
    for prefix in ("", "/c/rhodes"):
        page = soup(client.get(prefix + "/tools/search"))
        assert urlsplit(page.select_one('link[rel="canonical"]')["href"]).path == "/tools/search"
    assert not bad, bad


def test_visible_hidden_counts(client):
    issues = []
    for label, path in {**PAGES, **FRAGMENTS}.items():
        response = client.get(ARC + path, headers=HX if label in FRAGMENTS else {})
        if response.status_code != 200:
            continue
        page = soup(response)
        strings = [text(page)] + [
            node[attr]
            for attr in ("content", "title", "aria-label", "data-share-title", "data-share-text")
            for node in page.select(f"[{attr}]")
        ]
        for line in strings:
            for match in re.finditer(
                r"(?<!\d)1 (?:identified )?(?:photographs|photos|people|faces|identities|collections|historical events)\b",
                line,
            ):
                issues.append((label, line[max(0, match.start() - 28) : match.end() + 32]))
    print("grammar", issues)
    assert not issues, issues


@pytest.fixture
def tab(engine, client):
    assets = load_assets(CACHE, False)
    opened = []

    def create(label, width=320):
        ctx = engine.new_context(
            viewport={"width": width, "height": 720},
            is_mobile=width < 768,
            has_touch=width < 768,
            service_workers="block",
            reduced_motion="reduce",
        )
        page = ctx.new_page()
        issues = []
        page.set_default_timeout(3000)
        page.on("pageerror", lambda err: issues.append(str(err)[:140]))
        page.route("**/*", routing(client, assets, issues))
        opened.append((ctx, label, issues))
        response = page.goto(ORIGIN + ARC + PAGES[label])
        assert response and response.status == 200, (label, response)
        page.evaluate("document.fonts.ready")
        page.evaluate("() => new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r())))")
        return page

    yield create
    for ctx, label, issues in opened:
        if issues:
            print("browser issues", label, issues)
        ctx.close()


FOCUS = """() => {
 const e=document.activeElement, r=e.getBoundingClientRect(), s=getComputedStyle(e);
 const hit=document.elementFromPoint(Math.max(0,Math.min(innerWidth-1,r.x+r.width/2)),
                                    Math.max(0,Math.min(innerHeight-1,r.y+r.height/2)));
 return {tag:e.tagName,name:e.getAttribute('aria-label')||e.dataset.testid||e.title||e.innerText.slice(0,35),
  id:e.id,dialog:!!e.closest('#mobile-nav-overlay'), nav:!!e.closest('nav'),href:e.getAttribute('href'),
  visible:e.matches(':focus-visible') && r.width>1 && r.height>1 && r.bottom>0 && r.right>0 &&
    r.x<innerWidth && r.y<innerHeight && (e.contains(hit)||e.tagName==='MAIN') &&
    ((s.outlineStyle!=='none' && parseFloat(s.outlineWidth)>0) || s.boxShadow!=='none'),
  rect:[r.x,r.y,r.width,r.height].map(Math.round), outline:s.outline, shadow:s.boxShadow}
}"""


def press(page, key):
    page.keyboard.press(key)
    page.evaluate("() => new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r())))")
    return page.evaluate(FOCUS)


@pytest.mark.parametrize("width", [320, 1440])
def test_print_tab_order(tab, width):
    page = tab("print", width)
    seq = [press(page, key) for key in ("Tab", "Enter", "Tab", "Tab", "Shift+Tab")]
    print("skip traversal", width, seq)
    assert seq[0]["href"] == "#main-content" and seq[1]["id"] == "main-content"
    assert seq[2]["name"] == seq[-1]["name"] == "back-to-photos" and not seq[2]["nav"]
    assert all(x["visible"] for x in seq)
    assert page.locator("main h1").count() == 1


@pytest.mark.parametrize("label", ["print", "timeline", "search"])
def test_keyboard_dialog(tab, label):
    page = tab(label)
    seq = []
    for _ in range(6):
        seq.append(press(page, "Tab"))
        if seq[-1]["name"] == "Open navigation menu":
            break
    print("to menu", label, seq)
    assert seq[0]["href"] == "#main-content" and seq[-1]["name"] == "Open navigation menu"
    assert all(x["visible"] for x in seq)
    close = press(page, "Enter")
    print("opened", close)
    assert close["name"] == "Close menu" and close["dialog"] and close["visible"]
    dialog = page.get_by_role("dialog", name="Navigation menu")
    assert dialog.count() == 1
    expected = dialog.get_by_role("link").evaluate_all("els=>els.map(e=>e.getAttribute('href'))")
    assert expected
    page.screenshot(path=OUT / (label + "-dialog.png"))
    forward = [press(page, "Tab") for _ in range(len(expected) + 1)]
    reverse = [press(page, "Shift+Tab") for _ in range(len(expected) + 1)]
    after = press(page, "Escape")
    print("menu wrap", label, len(expected), after, [e for e in forward + reverse if not e["visible"]])
    assert [x["href"] for x in forward[:-1]] == expected
    assert [x["href"] for x in reverse[:-1]] == expected[::-1]
    assert forward[-1]["name"] == reverse[-1]["name"] == "Close menu"
    assert all(x["visible"] and x["dialog"] for x in forward + reverse)
    assert after["visible"] and after["name"] == "Open navigation menu"
    assert page.locator("[aria-expanded=false][aria-haspopup=dialog]").count() == 1
    press(page, "Space")
    assert press(page, "Enter")["name"] == "Open navigation menu"


@pytest.mark.parametrize(
    "label",
    [
        "home",
        "photos",
        "filtered",
        "empty",
        "collections",
        "collection",
        "print",
        "person",
        "gallery",
        "timeline",
        "one",
        "tools",
        "choose",
        "estimate",
        "fallback",
        "search",
    ],
)
def test_small_layout_and_names(tab, label):
    page = tab(label)
    stats = page.evaluate("""() => {
       const over=Array.from(document.querySelectorAll('body *')).filter(e=> {
         const r=e.getBoundingClientRect();return (r.left< -1 || r.right>321) && r.width>2 && r.height>2
       }).map(e=>[e.tagName,e.getAttribute('data-testid'),e.innerText?.slice(0,32),Math.round(e.getBoundingClientRect().right)]);
       return [innerWidth,document.documentElement.clientWidth,document.documentElement.scrollWidth,document.body.scrollWidth,over.slice(0,10)]
    }""")
    page.screenshot(path=OUT / (label + "-320.png"))
    record_links("rendered-" + label, BeautifulSoup(page.content(), "html.parser"), PAGES[label])
    session = page.context.new_cdp_session(page)
    tree = session.send("Accessibility.getFullAXTree")["nodes"]
    controls = []
    for node in tree:
        role = node.get("role", {}).get("value")
        if node["ignored"] or role not in (
            "button",
            "link",
            "combobox",
            "searchbox",
            "textbox",
            "spinbutton",
            "checkbox",
            "radio",
            "DisclosureTriangle",
            "tab",
            "slider",
            "switch",
            "menuitem",
        ):
            continue
        name = node.get("name", {}).get("value", "")
        controls.append((role, name))
    (OUT / (label + "-ax.json")).write_text(json.dumps(dict(size=stats, controls=controls), indent=2))
    missing = [(role, name) for role, name in controls if not name.strip()]
    print("320px", label, stats, "controls", len(controls), "empty", missing)
    if label == "timeline":
        print("selector names", [x for x in controls if x[0] == "combobox"])
        assert page.get_by_role("combobox", name=re.compile("^Person")).count() == 1
        assert page.get_by_role("combobox", name=re.compile("^Collection")).count() == 1
    if label == "search":
        assert page.get_by_role("textbox", name="Search the archive").count() == 1
    assert controls and not missing
    assert stats[0:4] == [320, 320, 320, 320] and not stats[4], stats


@pytest.mark.parametrize("count", [0, 1, 2])
def test_landing_counts(client, count):
    from app import main

    keys = {pid(n + 1) for n in range(count)}
    people = [dict(identity_id=str(n), state="INBOX") for n in range(count)]
    with (
        patch.object(main, "_get_community_photo_ids", return_value=keys),
        patch.object(main, "_get_community_identity_ids", return_value={p["identity_id"] for p in people}),
        patch.object(main.load_registry(), "list_identities", return_value=people),
    ):
        landing = fetch(client, "/")
    copy = text(landing)
    print("landing count", count, copy[:330])
    record_links("landing-" + str(count), landing, "/")
    if not count:
        assert "just getting started" in copy
    elif count == 1:
        assert "1 photo 1 identity" in copy and "1 person still needs a name" in copy
    else:
        assert "2 photos 2 identities" in copy and "2 people still need names" in copy


@pytest.mark.parametrize("label", ["home", "search", "timeline"])
def test_skip_navigation(tab, label):
    page = tab(label)
    seq = [press(page, key) for key in ("Tab", "Enter", "Tab")]
    print("other skip", label, [(t["tag"], t["name"], t["nav"]) for t in seq])
    assert seq[0]["href"] == "#main-content"
    assert page.locator("#main-content").count() == 1
    assert not seq[-1]["nav"] and seq[-1]["visible"]


@pytest.mark.parametrize("width", [320, 1440])
def test_open_correction(tab, width):
    page = tab("print", width)
    control = page.get_by_role("button", name="Correct this date")
    field = page.get_by_test_id("correction-year")
    assert control.count() == 1 and not field.is_visible()
    assert press(page, "Tab")["href"] == "#main-content"
    press(page, "Enter")
    traversal = []
    for _ in range(30):
        stop = press(page, "Tab")
        traversal.append((stop["name"], stop["visible"]))
        if stop["name"] == "Correct this date":
            break
    print("correction traversal", width, traversal)
    assert traversal[-1][0] == "Correct this date" and all(x[1] for x in traversal)
    press(page, "Enter")
    opened = field.is_visible()
    if not opened:
        control.click()
    print(
        "correction opened",
        width,
        opened,
        "click fallback",
        field.is_visible(),
        "dialogs",
        page.get_by_role("dialog").count(),
    )
    control.evaluate("e=>e.scrollIntoView({block:'center'})")
    page.screenshot(path=OUT / f"correction-{width}.png")
    assert opened or page.get_by_role("dialog").count(), "No editor or sign-in prompt"
    if opened:
        assert page.get_by_role("spinbutton", name="Actual year:").count() == 1
        assert page.evaluate("document.documentElement.scrollWidth") <= width


def test_htmx_search_keyboard(tab, client):
    page = tab("search")
    sent = []

    def search_only(route):
        req = route.request
        assert req.method == "POST" and req.url.startswith(ORIGIN + "/")
        sent.append(req.url)
        response = client.post(
            req.url,
            content=req.post_data,
            headers={k: v for k, v in req.headers.items() if k.startswith("hx-") or k in ("origin", "content-type")},
        )
        route.fulfill(status=response.status_code, content_type="text/html", body=response.content)

    page.route(ORIGIN + "/**/tools/search", search_only)
    page.route(ORIGIN + "/tools/search", search_only)
    order = []
    for _ in range(15):
        focused = press(page, "Tab")
        order.append((focused["name"], focused["visible"]))
        if focused["name"] == "Search the archive":
            break
    print("search focus", order)
    assert order[-1][0] == "Search the archive"
    page.keyboard.type("Photos from the 1920s")
    page.keyboard.press("Enter")
    link = page.locator("#search-results a").first
    link.wait_for()
    print("inline search", sent, link.inner_text(), link.get_attribute("href"))
    link.scroll_into_view_if_needed()
    page.screenshot(path=OUT / "search-result.png")
    assert sent == [ORIGIN + ARC + "/tools/search"]
    assert page.evaluate("document.documentElement.scrollWidth") == 320
    assert all(visible for _, visible in order)
    assert link.get_attribute("href") == ARC + "/photo/" + pid(62)


@pytest.mark.parametrize("url", [FULL, MORE])
@pytest.mark.parametrize("blank_last", [True, False])
def test_sparse_duplicate_keeps_only_year(client, url, blank_last):
    from app import main

    target = pid(72)
    docs = main._load_search_index()
    sparse = dict(photo_id=target, cache_photo_id=target, searchable_text="another index entry")
    both = [*docs, sparse] if blank_last else [sparse, *docs]

    def count():
        return keys(fetch(client, url + "&start=1936&end=1936")).count(target)

    before = count()
    with patch.object(main, "_load_search_index", return_value=both):
        after = count()
    print("sparse duplicate", url, "blank last", blank_last, "before/after", before, after)
    assert before == after == 1


def test_search_link_landing(client):
    emitted_link = search(client, "Photos from the 1920s").select_one('a[href*="/photo/"]')
    assert emitted_link
    url = emitted_link["href"]
    direct = ARC + "/photo/" + pid(62)
    results = [client.get(target).status_code for target in [url, direct]]
    print("search destination", url, direct, results)
    assert results == [200, 200] and urlsplit(url).path == direct


def test_estimate_picker_names(tab):
    page = tab("choose")
    names = page.locator("#estimate-photo-grid a").evaluate_all(
        """nodes=>nodes.map(n=>[n.getAttribute('aria-label'), n.querySelector('img').alt,n.innerText])"""
    )
    print("selector link names", len(names), Counter(tuple(n) for n in names))
    with_file = page.locator("input[type=file]")
    print("file chooser", with_file.aria_snapshot())
    duplicate = page.get_by_role("link", name="Archive photo 0 faces", exact=True).count()
    print("same accessible name", duplicate)
    assert len(names) > 1 and duplicate <= 1
