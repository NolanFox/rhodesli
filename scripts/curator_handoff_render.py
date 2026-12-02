"""Render one separately cleared, current story into a new private, self-contained preview."""

from datetime import date
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

import yaml

from scripts.curator_handoff import ledger, private_path
from scripts.curator_handoff_preview import _write_snapshot, current_edition, promote_new


def _run(command, directory, temp):
    environment = {"PATH": os.environ.get("PATH", os.defpath), "HOME": str(temp), "TMPDIR": str(temp)}
    result = subprocess.run(command, cwd=directory, env=environment, capture_output=True, text=True)
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip()
        raise ValueError(f"Local preview check failed. {detail[-1500:]}")


def _read(directory, relative):
    path = directory / relative
    if path.resolve() != path or not path.is_file():
        raise ValueError("Each reviewed input must be a regular file within its snapshot.")
    return path.read_bytes()


def _freeze(temp, snapshot, story, edition):
    endpoint, rows, version = edition
    relative = Path("export_staging") / story
    manifest = _read(snapshot, relative / "export-manifest.yaml")
    try:
        plan = yaml.safe_load(manifest)
    except yaml.YAMLError as exc:
        raise ValueError("Invalid editorial manifest YAML.") from exc
    if not isinstance(plan, dict) or plan.get("status") != "frozen-approved":
        raise ValueError("The separate editorial manifest must be frozen-approved.")
    if plan.get("manifest_version") != version:
        raise ValueError("The receiving desk has a newer approval set. Prepare and review a fresh snapshot.")
    mdx = _read(snapshot, relative / "approved" / (story + ".mdx"))
    empty_date = None
    if not rows:
        try:
            meta = yaml.safe_load(mdx.decode().split("---\n", 2)[1])
            empty_date = date.fromisoformat(meta["date"]).isoformat()
        except (ValueError, IndexError, TypeError, KeyError, UnicodeError, yaml.YAMLError) as exc:
            raise ValueError("Invalid date in the retired story preview.") from exc
    # Rebuild from receiver-held bytes while its current approval set remains read-locked.
    vault = temp / "vault"
    _write_snapshot(vault, story, endpoint[0], rows, {}, version, empty_date=empty_date)
    staging = vault / relative
    clean = yaml.safe_load((staging / "export-manifest.yaml").read_bytes())
    expected = {a["source"] for a in clean["assets"]}
    assets, stories = plan.get("assets"), plan.get("story_text")
    if not isinstance(assets, list) or not isinstance(stories, list) or len(stories) != 1:
        raise ValueError("Expected one scoped article and its images.")
    if not isinstance(stories[0], dict) or stories[0].get("slug") != story:
        raise ValueError("The editorial manifest includes an unrelated story.")
    if not all(
        isinstance(a, dict) and a.get("id") == Path(str(a.get("source"))).stem and a.get("source") == a.get("target")
        for a in assets
    ):
        raise ValueError("The editorial manifest includes an unrelated image.")
    if len(assets) != len(expected) or {a.get("source") for a in assets} != expected:
        raise ValueError("The editorial manifest differs from the receiver's current approved images.")
    for name in [*expected, story + ".mdx"]:
        if _read(snapshot, relative / "approved" / name) != (staging / "approved" / name).read_bytes():
            raise ValueError("The editorial copy differs from the receiving desk's current permission.")
    (staging / "export-manifest.yaml").write_bytes(manifest)
    return vault, expected


def _compile(site, site_code, story, deliverable, temp):
    deps = site_code / "node_modules"
    if not deps.is_dir() or not shutil.which("node"):
        raise ValueError("The installed genealogy site dependencies and Node.js are needed for local preview.")
    shutil.copyfile(site_code / "content-collections.ts", site / "content-collections.ts")
    shutil.copyfile(Path(__file__).with_suffix(".mjs"), site / "render.mjs")
    (site / "package.json").write_text('{"type":"module","private":true}')
    links = site / "node_modules"
    links.mkdir()
    for package in deps.iterdir():
        if not package.name.startswith("."):
            (links / package.name).symlink_to(package)
    _run(["node", "render.mjs", story, str(deliverable / "index.html")], site, temp)


def render(workspace, snapshot, story, output, *, exporter, site_code, execute=False):
    if not isinstance(story, str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", story):
        raise ValueError("Choose a lowercase site story slug.")
    output, snapshot, workspace = (private_path(value) for value in (output, snapshot, workspace))
    if os.path.lexists(output):
        raise ValueError("Choose a new preview directory. Existing previews and build caches cannot be reused.")
    if any(output.is_relative_to(p) or p.is_relative_to(output) for p in (snapshot, workspace)) or any(
        (p / "export-receipts").is_dir() for p in output.parents
    ):
        raise ValueError("Choose a separate preview directory outside your receivers, snapshots and earlier previews.")
    if not output.parent.is_dir():
        raise ValueError("Choose an existing private parent directory for the preview.")
    site_code, exporter = Path(site_code).resolve(strict=True), Path(exporter).resolve(strict=True)
    with (
        ledger(workspace, execute=False) as db,
        tempfile.TemporaryDirectory(dir=output.parent, prefix=".preview-") as tmp,
    ):
        temp = Path(tmp)
        vault, images = _freeze(temp, snapshot, story, current_edition(db))
        site = temp / "site"
        site.mkdir()
        _run(["git", "init", "-q"], site, temp)
        (vault / "scripts").mkdir()
        shutil.copyfile(exporter, vault / "scripts/story_export.py")
        command = [sys.executable, str(vault / "scripts/story_export.py"), "--story", story, "--site-dir", str(site)]
        _run(command, vault, temp)
        article = f"content/stories/{story}.mdx"
        if not (site / article).is_file():
            raise ValueError(
                f"The exporter at {exporter} did not write {article}. "
                "Pass --exporter from a vault checkout that exports approved story_text as well as images."
            )
        baseline = site / "content/fidelity/legacy-story-hashes.json"
        baseline.parent.mkdir()
        baseline.write_text("{}")
        (site / "scripts").mkdir()
        guard = site / "scripts/ci_guard.py"
        shutil.copyfile(site_code / "scripts/ci_guard.py", guard)
        _run([sys.executable, str(guard)], site, temp)
        receipt_file = Path("export-receipts") / (story + ".json")
        receipt = json.loads((site / receipt_file).read_bytes())
        expected = {article, *(f"public/stories/{story}/{name}" for name in images)}
        if receipt.get("story") != story or {r["target"] for r in receipt["files"]} != expected:
            raise ValueError("The exporter returned files outside the reviewed story.")
        deliverable = temp / "deliverable"
        deliverable.mkdir(mode=0o700)
        for path in [*sorted(expected), receipt_file]:
            target = deliverable / path
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(site / path, target)
        _compile(site, site_code, story, deliverable, temp)
        digest = sha256((deliverable / "index.html").read_bytes()).hexdigest()
        if execute:
            promote_new(deliverable, output)
    return {"story": story, "approved_images": len(images), "page_sha256": digest}
