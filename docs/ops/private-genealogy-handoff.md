# Receive a private genealogy handoff

The archive curator can transfer an approved photograph, caption, identification and selected source readings to a named private destination. The receiver creates a private source dossier and a candidate story bundle. A separate editorial review controls which words and pixels may cross to a site preview.

## At the archive desk

1. In **Context and sharing**, review the wording of any inscriptions, translations or historical context you want to include.
2. Open **Manage sharing and private feedback**. Choose **Private genealogy or storytelling handoff**, enter the receiving destination, and select the image and caption you have permission to send. **Include reviewed source evidence in a private handoff** lets you select individual accepted readings with their source locators and citations.
3. To include an identification, choose the current human confirmation and record the separate association permission. Select the evidence-note checkbox if its wording can also travel. A private source reference or GEDCOM association can identify the person without revealing the rest of a tree.
4. Save the approval. Under **Export an approved handoff**, select the approved items, enter their destination and download the ZIP. Transfer the packet over the private channel agreed with the receiver. Its receipt records approval and checksums. Authenticate the sender through that channel.

When sending two catalog records for one photograph, enter each catalog citation as its own source credit and approve each full photograph for the same destination. Select both approvals under **Export an approved handoff** and check **Include reviewed Same scan links**. If the curator recorded **Same scan** under **Possible copies**, the receiving researcher can follow a link in either private source dossier, see both citations and inspect the separate original checksums. The checkbox starts clear. Crops, unselected photographs, suggested comparisons and comparison notes stay outside this option.

## At the receiving desk

Use the archive project environment with PyYAML and python-gedcom. Keep the receiver and generated snapshots in dedicated private storage outside Git checkouts. Use the same destination label the curator approved. The first packet binds this receiver to its destination and archive collection.

```sh
python -m scripts.curator_handoff receive reviewed.zip \
  --destination "Family research desk" --workspace ~/PrivatePhotos/Received --execute

python -m scripts.curator_handoff prepare \
  --workspace ~/PrivatePhotos/Received --output ~/PrivatePhotos/Review-01 \
  --story family-photograph --gedcom ~/PrivatePhotos/tree.ged --execute
```

Omit `--execute` to validate either operation. Supply the identical local GEDCOM export used by the curator to resolve a selected sitter to the original cross-reference, display name and full tree checksum. You can pass `--gedcom` more than once for multiple versions. Without the tree, the dossier retains the scoped person reference for later resolution.

Each preparation creates a new snapshot.

| Location | Contents |
|---|---|
| `sources/*.md` | Private vault source dossiers with YAML frontmatter, selected wording, source locators, evidence revisions, consent and any authorized identification |
| `sources/_images/` | The approved re-encoded copies. The dossier separately records any supplied original and derivative checksums |
| `export_staging/<story>/approved/` | The permitted derivative and candidate preview MDX. The article carries the approved caption and source credit. Person references, private evidence and grants stay in the dossier |
| `export_staging/<story>/export-manifest.yaml` | A draft matching the genealogy vault's story exporter. `people`, pixel review, publication permission and prose privacy review require separate editorial decisions |

The receiving operator can review and admit the source dossier using the vault's existing source-note workflow. Its `source_class` is `derivative_user_curated`. GEDCOM cross-references refer to a particular export. A dossier gets a vault-person link only after the researcher has established that mapping.

The receiving desk can build a standalone private preview with the actual vault exporter, site guard and site content compiler. Freeze a manifest only after the responsible reviewer verifies the destination, rights, exact wording, image pixels and people covered. `people: null` in a draft deliberately leaves that decision open. A private handoff carries its own research permission. The story manifest carries its own publication permission. The generated MDX starts with the site's `preview` status.

After the independent editorial review, freeze the snapshot's manifest. Use the current receiving workspace, the exact snapshot and a new output directory under an existing private parent. The site checkout needs its normal installed Node dependencies.

```sh
python -m scripts.curator_handoff render --workspace ~/PrivatePhotos/Received \
  --snapshot ~/PrivatePhotos/Review-01 --story family-photograph \
  --exporter /path/to/fox-genealogy/scripts/story_export.py \
  --site-code /path/to/genealogy-site --output ~/PrivatePhotos/Preview-01 --execute
```

Open `Preview-01/index.html` locally. The directory contains the rendered page, approved article, receipt and permitted image copies. The command checks the frozen selections against the current receiver, runs the unchanged exporter, guard and site compiler in private temporary storage, and installs the finished directory atomically. Reusing an old output or rendering an outdated snapshot stops the operation. Omitting `--execute` runs the same checks and discards the temporary build. The approval-set version identifies the receiver's active approvals. The receipt hashes identify the actual exported files.

On the curator's Mac the December 2 replay used `--exporter "$HOME/fox-lanes/dec01-story-export-tools/scripts/story_export.py" --site-code "$HOME/genealogy-site"`. That exporter handles both images and approved `story_text`. The version in the local `~/fox-genealogy` main checkout on that date exports images only. On another machine use an exporter with the same capability. [Tested vault revision](https://github.com/NolanFox/fox-genealogy/commit/d05d762103b3f9eb789547d495bf022a976e4904)

## Correct or withdraw material

1. Correct the evidence at its source. A changed selected reading or identity blocks another export of that approval.
2. Withdraw the superseded sharing approval. Approve the corrected selection for the same destination and download its new handoff. Every packet includes that collection and destination's explicit withdrawal references.
3. To send only withdrawals, use **Download withdrawal notice**. Import it with the same `receive` command.
4. After correcting a **Same scan** decision, export both full photographs again with the comparison checkbox selected. Receive that packet and prepare a new snapshot to see the correction. A later replay of the older review cannot reinstate it. Withdrawing either image approval also retires its link.
5. Prepare a new snapshot and review the current packets there. Repeating a transfer is idempotent. A replayed old packet cannot revive a retired approval. Earlier snapshots and already delivered copies retain their historical bytes.

Render the current snapshot to a new sibling directory after every correction or withdrawal. A fully withdrawn edition contains the retirement text and no image. Older previews can still contain withdrawn pixels and build caches. The receiving command refuses to update them in place. The vault exporter alone prunes old images only when a replacement manifest contains images. A live site withdrawal still goes through its maintainer and usual release process.

## Rehearse the downstream contract

The synthetic integration test runs the operator forms, an actual GEDCOM, the receiving commands, and copies of the named vault exporter and site CI guard in temporary directories. It tests a refused draft, a separately reviewed preview, a replacement approval and a final withdrawal.

```sh
RHODESLI_STORY_EXPORTER=/path/to/fox-genealogy/scripts/story_export.py \
RHODESLI_GENEALOGY_SITE=/path/to/genealogy-site \
python -m pytest -q tests/test_curator_handoff_downstream.py
```

The receipt schema describes the ZIP's `receipt.json`. A receiver also checks destination, image hashes, declared files, crop-to-person correspondence, and consistency with stored approvals. [Machine-readable receipt schema](private-genealogy-handoff.schema.json)
