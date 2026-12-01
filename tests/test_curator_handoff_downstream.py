"""Opt-in compatibility rehearsal with read-only copies of downstream exporter and CI guard."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest
import yaml

from tests.test_curator_evidence_exchange import archive
from tests.test_curator_handoff import run_workflow


def test_actual_story_exporter_and_site_guard(archive, tmp_path):
    exporter, site_source = (os.getenv(key) for key in ("RHODESLI_STORY_EXPORTER", "RHODESLI_GENEALOGY_SITE"))
    if not exporter or not site_source:
        pytest.skip("Set RHODESLI_STORY_EXPORTER and RHODESLI_GENEALOGY_SITE to run the external contract rehearsal.")
    snapshots = run_workflow(archive, tmp_path)
    outputs = []
    for i, snapshot in enumerate(snapshots[:3]):
        story = snapshots[3]
        # A clean disposable preview also retires the last image of a fully withdrawn story.
        site = tmp_path / f"site-{i + 1}"
        site.mkdir()
        subprocess.run(["git", "init", "-q", site], check=True)
        (site / "content/fidelity").mkdir(parents=True)
        (site / "content/fidelity/legacy-story-hashes.json").write_text("{}")
        (site / "scripts").mkdir()
        shutil.copyfile(Path(site_source) / "scripts/ci_guard.py", site / "scripts/ci_guard.py")
        (snapshot / "scripts").mkdir()
        runner = snapshot / "scripts/story_export.py"
        shutil.copyfile(exporter, runner)
        cmd = [sys.executable, str(runner), "--story", story, "--site-dir", str(site)]
        denied = subprocess.run([*cmd, "--dry-run"], capture_output=True, text=True)
        assert denied.returncode and "frozen-approved" in denied.stderr
        manifest = snapshot / "export_staging" / story / "export-manifest.yaml"
        plan = yaml.safe_load(manifest.read_text())
        # Synthetic stand-in for a separate human publication and pixel review, exclusively for this scratch site.
        assert plan["status"] == "draft"
        plan["status"] = "frozen-approved"
        for a in plan["assets"]:
            a.update(
                pixel_review="approved",
                publication_permission="approved",
                people=[{"name": "Synthetic sitter", "status": "deceased"}],
            )
        plan["story_text"][0].update(privacy_review="approved", publication_permission="approved", people=[])
        manifest.write_text(yaml.safe_dump(plan), encoding="utf-8")
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        guard = subprocess.run([sys.executable, str(site / "scripts/ci_guard.py")], capture_output=True, text=True)
        assert guard.returncode == 0, guard.stdout + guard.stderr
        receipt = json.loads((site / "export-receipts" / (story + ".json")).read_text())
        mdx = (site / "content/stories" / (story + ".mdx")).read_text()
        assert "status: preview" in mdx and "gedcom:" not in mdx and "Synthetic quay register" not in mdx
        assert len(receipt["files"]) == (2 if i < 2 else 1)
        outputs.append(mdx)
    assert "Quay in 1932." in outputs[0] and "Quay in 1933." in outputs[1] and "Quay in 1932." not in outputs[1]
    assert "No current photo approvals." in outputs[2]


def test_render_current_permissions_into_fresh_sibling(archive, tmp_path, monkeypatch):
    from hashlib import sha256

    from scripts import curator_handoff_render as renderer
    from scripts.curator_handoff_render import render

    exporter, site = (os.getenv(key) for key in ("RHODESLI_STORY_EXPORTER", "RHODESLI_GENEALOGY_SITE"))
    if not exporter or not site or not shutil.which("node") or not (Path(site) / "node_modules").exists():
        pytest.skip("Set the two downstream paths and provide Node and installed site dependencies.")
    forbidden = [
        b"Unapproved working transcription",
        b"Disambiguated by date",
        b"Private fixture vault",
        b"Synthetic quay register",
        b"gedcom:",
        b"@I1@",
        b"UNRELATED_BUILD_CACHE",
        b"NEVER_APPROVED_PIXELS",
    ]
    paths, private_snapshots, prior_trees, image_bytes = [], [], [], []
    kwargs = {"exporter": exporter, "site_code": site, "execute": True}

    def contents(folder):
        return {str(p.relative_to(folder)): p.read_bytes() for p in folder.rglob("*") if p.is_file()}

    compiler_checks = []
    actual_compile = renderer._compile

    def inspect_compiler(site_dir, site_code, story, result, temp):
        actual_compile(site_dir, site_code, story, result, temp)
        artifacts = contents(site_dir / ".content-collections")
        assert any("generated/" in f for f in artifacts)
        assert all(not any(token in data for token in forbidden) for data in artifacts.values())
        generation = len(compiler_checks) + 1
        expected = (b"Quay in 1932.", b"Quay in 1933.", b"No current photo approvals.")[generation - 1]
        assert any(expected in data for f, data in artifacts.items() if "generated/" in f)
        if generation > 1:
            assert all(b"Quay in 1932." not in data for data in artifacts.values())
        if generation == 3:
            assert all(b"Quay in 1933." not in data for data in artifacts.values())
        compiler_checks.append(
            {
                "edition": generation,
                "compiler_files_inspected": sorted(artifacts),
                "public_files": sorted(contents(result)),
            }
        )

    monkeypatch.setattr(renderer, "_compile", inspect_compiler)

    def edition(index, receiver, snapshot, story):
        target = tmp_path / f"render-{index}"
        source = snapshot / "export_staging" / story
        manifest = source / "export-manifest.yaml"
        if index == 1:
            with pytest.raises(ValueError, match="frozen-approved"):
                render(receiver, snapshot, story, target, **kwargs)
            assert not target.exists()
        frozen = yaml.safe_load(manifest.read_text())
        frozen["status"] = "frozen-approved"
        for asset in frozen["assets"]:
            asset.update(people=[], pixel_review="approved", publication_permission="approved")
        frozen["story_text"][0].update(people=[], privacy_review="approved", publication_permission="approved")
        if index == 1:
            altered = {**frozen, "story_text": [{**frozen["story_text"][0], "slug": "unrelated-sibling"}]}
            manifest.write_text(yaml.safe_dump(altered))
            with pytest.raises(ValueError, match="unrelated story"):
                render(receiver, snapshot, story, target, **kwargs)
            extra = {
                **frozen["assets"][0],
                "id": "sibling-private",
                "source": "sibling-private.jpg",
                "target": "sibling-private.jpg",
            }
            manifest.write_text(yaml.safe_dump({**frozen, "assets": [*frozen["assets"], extra]}))
            with pytest.raises(ValueError, match="current approved images"):
                render(receiver, snapshot, story, target, **kwargs)
            assert not target.exists()
        manifest.write_text(yaml.safe_dump(frozen))
        (source / "approved" / "sibling-private.jpg").write_bytes(b"NEVER_APPROVED_PIXELS")
        if index > 1:
            with pytest.raises(ValueError, match="cannot be reused"):
                render(receiver, snapshot, story, paths[-1], **kwargs)
            with pytest.raises(ValueError, match="newer approval set"):
                render(receiver, private_snapshots[-1], story, target, **kwargs)
            assert contents(paths[-1]) == prior_trees[-1] and not target.exists()
        approved = render(receiver, snapshot, story, target, **kwargs)
        assert approved["approved_images"] == int(index < 3)
        output = contents(target)
        assert not any(any(token in data for token in forbidden) for data in output.values())
        assert len(output) == (4 if index < 3 else 3)
        page = output["index.html"]
        assert sha256(page).hexdigest() == approved["page_sha256"]
        for f, data in output.items():
            if f.endswith(".jpg"):
                image_bytes.append(data)
            elif f.endswith((".mdx", ".html")):
                word = ("Quay in 1932.", "Quay in 1933.", "No current photo approvals.")[index - 1].encode()
                assert word in data
                if index > 1:
                    assert b"Quay in 1932." not in data
        if index < 3:
            assert b'src="public/stories/' in page and len(image_bytes) == index
        else:
            assert not any(f.endswith(".jpg") for f in output) and b"<img" not in page
            assert not any(img in data for img in image_bytes for data in output.values())
        # Deliberately dirty the historical builds. Any in-place incremental compiler or
        # directory copy could keep these files even after the final image withdrawal.
        if index < 3:
            for name in (
                "public/stories/unrelated-sibling/other.jpg",
                ".next/cache/stale.bin",
                ".content-collections/generated/private-sentinel.js",
            ):
                path = target / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"UNRELATED_BUILD_CACHE")
        paths.append(target)
        private_snapshots.append(snapshot)
        prior_trees.append(contents(target))

    run_workflow(archive, tmp_path, on_edition=edition)
    assert all(contents(path) == prior for path, prior in zip(paths, prior_trees))
    assert not list(tmp_path.glob(".preview-*"))
    assert len(compiler_checks) == 3
    (tmp_path / "synthetic-compiler-audit.json").write_text(json.dumps(compiler_checks, indent=2))
