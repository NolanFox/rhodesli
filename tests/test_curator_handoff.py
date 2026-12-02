"""Replay a private photo, corrected verso, scoped GEDCOM and withdrawal through the operator forms."""

from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

import pytest
import yaml

from scripts import curator_evidence as evidence
from scripts import curator_genealogy as genealogy
from scripts.curator_handoff import receive
from scripts.curator_handoff_preview import prepare
from tests.test_curator_evidence_exchange import archive, _caption, _choice, _HEADERS, _values
from tests.test_curator_genealogy import GEDCOM

DEST = "Private fixture vault"


def run_workflow(archive, tmp_path, on_edition=None):
    app, operator, items = archive
    desk = app.state.desk
    front, back = items["postcard-front.jpg"], items["postcard-back.jpg"]
    tree = tmp_path / "snapshot.ged"
    tree.write_bytes(GEDCOM)
    source = genealogy.import_reference(desk.workspace, front.collection_ref, tree.name, GEDCOM)
    people, _ = genealogy.search(desk.workspace, front.collection_ref, source["digest"], "Alex Vale")
    person = next(row for row in people if row["xref"] == "@I1@")
    _, rev = desk.review(
        front, "photo", "", "human_confirmed", "Fixture archivist", "Disambiguated by date", person_ref=person["id"]
    )
    cap = _caption(front, back)
    cap = evidence.decide(
        front.bundle,
        cap["id"],
        outcome="accepted",
        reviewer="Caption reviewer",
        reviewed_text="Quay in 1932.",
        prior_revision=cap["decision"]["revision"],
    )
    original = evidence.propose(
        front.bundle,
        front.photo_id,
        source_photo_id=back.photo_id,
        kind="historical_context",
        locator="Verso, line 2",
        citation="Synthetic quay register, sheet 12",
        source_excerpt="Unapproved working transcription",
        interpretation="Earliest landing in 1932.",
        provenance="human",
        author="Synthetic reader",
        confidence="uncertain",
        verbatim="",
    )
    current = evidence.decide(
        front.bundle, original["id"], outcome="accepted", reviewer="Curator", reviewed_text="Landing in 1932."
    )

    def approve(accepted):
        fields = _values(
            app,
            front,
            purpose="private_handoff",
            authorized_destination=DEST,
            asset_ref=front.primary["asset_ref"],
            credit="Synthetic photo collection",
            consent="Photo and selected evidence grant",
            approver="Independent curator",
            variant=_choice(operator, front),
            approved="yes",
            association=f"photo|{rev}",
            association_consent="Approved for one private tree record",
            include_association_note="yes",
            caption_id=f"{cap['id']}|{cap['decision']['revision']}",
            evidence_selection=f"{accepted['id']}|{accepted['decision']['revision']}",
        )
        assert operator.post("/curator-evidence/approve", data=fields, headers=_HEADERS).status_code == 303
        from scripts import curator_exchange as exchange

        return next(
            r["id"] for r in exchange.list_approvals(desk.workspace, front.collection_ref) if not r["revoked_at"]
        )

    def transfer(approval, filename, action="export"):
        data = _values(app, front, destination=DEST)
        if approval:
            data["selected"] = [approval]
        response = operator.post("/curator-evidence/" + action, data=data, headers=_HEADERS)
        assert response.status_code == 200, response.text
        packet = tmp_path / filename
        packet.write_bytes(response.content)
        return packet

    def revoke(ref):
        response = operator.post(
            "/curator-evidence/revoke", data=_values(app, front, record=ref, record_type="approval"), headers=_HEADERS
        )
        assert response.status_code == 303

    output = tmp_path / "receiver"
    first = approve(current)
    old = transfer(first, "first.zip")
    assert receive(old, output, DEST)["new_approvals"] == 1 and not output.exists()
    with pytest.raises(ValueError, match="different destination"):
        receive(old, output, "Other recipient", execute=True)
    assert receive(old, output, DEST, execute=True)["new_approvals"] == 1
    assert receive(old, output, DEST, execute=True)["new_approvals"] == 0
    story = "harbour-photograph"
    a = tmp_path / "edition-1"
    assert prepare(output, a, story, gedcom=tree, execute=True)["resolved_people"] == 1
    notes = list((a / "sources").glob("*.md"))
    assert len(notes) == 1
    dossier = yaml.safe_load(notes[0].read_text().split("---", 2)[1])
    assert dossier["genealogy_association"]["gedcom_xref"] == "@I1@"
    assert dossier["genealogy_association"]["gedcom_sha256"] == sha256(GEDCOM).hexdigest()
    assert (
        dossier["genealogy_association"]["person_ref"] == person["id"]
        and dossier["genealogy_association"]["display_name"] == person["name"]
    )
    assert dossier["original_image"] is None and dossier["original_sha256"] == front.primary["sha256"]
    assert dossier["identification_note"] == "Disambiguated by date"
    (evidence_row,) = dossier["reviewed_evidence"]
    assert evidence_row["source_sha256"] == back.primary["sha256"] and evidence_row["locator"] == "Verso, line 2"
    assert evidence_row["citation"] == "Synthetic quay register, sheet 12" and evidence_row["confidence"] == "uncertain"
    assert "Unapproved working transcription" not in notes[0].read_text()
    mismatch = tmp_path / "other.ged"
    mismatch.write_bytes(GEDCOM.replace(b"3 MAY 2020", b"4 MAY 2020"))
    with pytest.raises(ValueError, match="exact local GEDCOM"):
        prepare(output, tmp_path / "bad-tree", story, gedcom=mismatch, execute=True)
    assert not (tmp_path / "bad-tree").exists()
    manifest = yaml.safe_load((a / "export_staging" / story / "export-manifest.yaml").read_text())
    assert manifest["status"] == "draft" and manifest["assets"][0]["people"] is None
    mdx = (a / "export_staging" / story / "approved" / (story + ".mdx")).read_text()
    assert "Quay in 1932." in mdx and "Synthetic photo collection" in mdx
    assert all(t not in mdx for t in ("@I1@", "Landing in", "gedcom:", "Verso,", "grant", "Synthetic quay register"))
    if on_edition:
        on_edition(1, output, a, story)
    corrected = evidence.decide(
        front.bundle,
        original["id"],
        outcome="accepted",
        reviewer="Second reader",
        prior_revision=current["decision"]["revision"],
        reviewed_text="Landing in 1933.",
    )
    stale = operator.post(
        "/curator-evidence/export", data=_values(app, front, destination=DEST, selected=[first]), headers=_HEADERS
    )
    assert stale.status_code == 400
    revoke(first)
    cap = evidence.decide(
        front.bundle,
        cap["id"],
        outcome="accepted",
        reviewer="Caption reviewer",
        reviewed_text="Quay in 1933.",
        prior_revision=cap["decision"]["revision"],
    )
    second = approve(corrected)
    new = transfer(second, "corrected.zip")
    result = receive(new, output, DEST, execute=True)
    assert (result["new_approvals"], result["new_withdrawals"]) == (1, 1)
    assert receive(old, output, DEST, execute=True)["new_approvals"] == 0
    b = tmp_path / "edition-2"
    assert prepare(output, b, story, gedcom=tree, execute=True)["active_approvals"] == 1
    changed = b / "sources" / notes[0].name
    assert "Landing in 1933." in changed.read_text() and "Landing in 1932." not in changed.read_text()
    if on_edition:
        on_edition(2, output, b, story)
    revoke(second)
    notice = transfer(None, "withdrawn.zip", "withdrawals")
    with ZipFile(notice) as z:
        assert z.namelist() == ["receipt.json"]
        assert not json.loads(z.read("receipt.json"))["assets"]
    receive(notice, output, DEST, execute=True)
    assert receive(new, output, DEST, execute=True)["new_approvals"] == 0
    c = tmp_path / "edition-withdrawn"
    assert prepare(output, c, story, execute=True)["active_approvals"] == 0
    assert not list((c / "sources").glob("*.md")) and not list(
        (c / "export_staging" / story / "approved").glob("*.jpg")
    )
    if on_edition:
        on_edition(3, output, c, story)
    return a, b, c, story


def test_source_approval_gates_resolved_person_correction_and_retirement(archive, tmp_path):
    run_workflow(archive, tmp_path)


def test_transfer_rejects_extra_files_before_opening_receiver(tmp_path):
    packet = tmp_path / "bad.zip"
    with ZipFile(packet, "w") as z:
        z.writestr(
            "receipt.json",
            json.dumps(
                {
                    "schema": "rhodesli-private-exchange/1",
                    "purpose": "private_handoff",
                    "collection_ref": "fixture",
                    "exported_at": 1,
                    "destination": DEST,
                    "assets": [],
                    "withdrawn_approvals": ["a" * 32],
                }
            ),
        )
        z.writestr("unapproved.jpg", b"extra")
    with pytest.raises(ValueError, match="unapproved files"):
        receive(packet, tmp_path / "receiver", DEST, execute=True)
    assert not (tmp_path / "receiver").exists()


def test_two_private_crops_of_one_scan_keep_separate_source_references(archive, tmp_path):
    from dataclasses import replace
    from PIL import Image
    from scripts import curator_exchange as exchange

    app, _, items = archive
    desk = app.state.desk
    original = items["postcard-front.jpg"]
    regions = ["synthetic-left", "synthetic-right"]
    item = replace(original, photo={**original.photo, "face_ids": regions})
    crops = item.bundle / "crops"
    crops.mkdir(exist_ok=True)
    approvals = []
    for region, color in zip(regions, ["teal", "navy"]):
        Image.new("RGB", (50, 40), color).save(crops / (region + ".jpg"))
        variant = "crop:" + region
        approvals.append(
            exchange.approve(
                desk.workspace,
                item,
                asset_ref=item.primary["asset_ref"],
                purpose="private_handoff",
                credit="Fixture album",
                consent="Two anonymous regions",
                approver="Reader",
                variant=variant,
                expected_image_sha256=sha256(exchange.derivative(item, variant)).hexdigest(),
                authorized_destination=DEST,
            )
        )
    packet = tmp_path / "regions.zip"
    packet.write_bytes(exchange.export_bundle(desk.workspace, item.collection_ref, approvals, destination=DEST))
    with ZipFile(packet) as z:
        assets = json.loads(z.read("receipt.json"))["assets"]
    assert [a["crop_ref"] for a in assets] == regions and all(a["genealogy_association"] is None for a in assets)
    receive(packet, tmp_path / "receiver", DEST, execute=True)
    output = tmp_path / "separate"
    assert prepare(tmp_path / "receiver", output, "two-sitters", execute=True)["active_approvals"] == 2
    dossiers = [yaml.safe_load(p.read_text().split("---", 2)[1]) for p in (output / "sources").glob("*.md")]
    assert {d["crop_ref"] for d in dossiers} == set(regions) and len({d["source_id"] for d in dossiers}) == 2


def test_private_outputs_cannot_land_in_checkout_or_replace_concurrent_target(tmp_path, monkeypatch):
    from scripts import curator_handoff_preview as preview

    packet = tmp_path / "notice.zip"
    with ZipFile(packet, "w") as z:
        z.writestr(
            "receipt.json",
            json.dumps(
                {
                    "schema": "rhodesli-private-exchange/1",
                    "purpose": "private_handoff",
                    "collection_ref": "fixture",
                    "exported_at": 1,
                    "destination": DEST,
                    "assets": [],
                    "withdrawn_approvals": ["a" * 32],
                }
            ),
        )
    repo = tmp_path / "site"
    repo.mkdir()
    (repo / ".git").write_text("gitdir: another-location\n")
    with pytest.raises(ValueError, match="outside every Git"):
        receive(packet, repo / "private", DEST, execute=True)
    ws = tmp_path / "desk"
    receive(packet, ws, DEST, execute=True)
    with pytest.raises(ValueError, match="outside every Git"):
        prepare(ws, repo / "public" / "bad", "story", execute=True)
    target = tmp_path / "concurrent"

    def occupy(*args):
        target.mkdir()
        (target / "kept").write_text("other operator")

    monkeypatch.setattr(preview, "_write_snapshot", occupy)
    with pytest.raises(ValueError, match="already created"):
        prepare(ws, target, "story", execute=True)
    assert list(target.iterdir()) == [target / "kept"]

    # An external process could race the final rename with a newly created *empty*
    # directory. POSIX replace would silently remove it; an exclusive rename must refuse.
    competitor = tmp_path / "empty-competitor"
    competitor.mkdir()
    owner_inode = competitor.stat().st_ino
    stage = tmp_path / "ready-to-promote"
    stage.mkdir()
    (stage / "done").touch()
    with pytest.raises(ValueError, match="already created"):
        preview.promote_new(stage, competitor)
    assert competitor.stat().st_ino == owner_inode and not list(competitor.iterdir())
    assert (stage / "done").is_file()


def test_public_caption_is_literal_mdx_text():
    from scripts.curator_handoff_preview import _literal

    text = 'import {families} from "a ledger" & <a> Québec'
    assert json.loads(_literal(text)[1:-1]) == text


def test_render_reports_image_only_exporter_and_leaves_no_preview(tmp_path):
    from scripts.curator_handoff_render import render

    packet = tmp_path / "withdrawal.zip"
    with ZipFile(packet, "w") as out:
        out.writestr("receipt.json", json.dumps({
            "schema": "rhodesli-private-exchange/1", "purpose": "private_handoff",
            "destination": DEST, "collection_ref": "fixture", "exported_at": 1,
            "assets": [], "withdrawn_approvals": ["b" * 32],
        }))
    receiver, snapshot, preview = (tmp_path / name for name in ("receiver", "snapshot", "preview"))
    receive(packet, receiver, DEST, execute=True)
    prepare(receiver, snapshot, "retired", execute=True)
    manifest = snapshot / "export_staging/retired/export-manifest.yaml"
    plan = yaml.safe_load(manifest.read_bytes())
    plan["status"] = "frozen-approved"
    plan["story_text"][0].update(people=[], privacy_review="approved", publication_permission="approved")
    manifest.write_text(yaml.safe_dump(plan))
    exporter = tmp_path / "legacy_exporter.py"
    # The legacy images-only exporter succeeds on an empty image list without emitting MDX.
    exporter.write_text("pass\n")
    with pytest.raises(ValueError, match=r"legacy_exporter.py did not write .*retired.mdx.*--exporter.*story_text"):
        render(receiver, snapshot, "retired", preview, exporter=exporter, site_code=tmp_path, execute=True)
    assert not preview.exists()
