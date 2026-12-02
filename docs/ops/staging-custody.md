# Preserve an existing staging volume

A custody copy keeps evidence of what the volume contained at the time of reading. A checksum establishes byte equality. Release needs its own named curator decision, destination and rights evidence. A withheld batch can stay outside all import, processing, gallery and sharing paths while other archive development continues.

## Inspect without transferring media

Save the authorized staging listing in an owner-only directory outside Git. The normal planning command has no network side effects.

```sh
python -m scripts.quarantine_staging --listing "$custody/listing.json"
python -m scripts.inspect_staged_backlog --listing "$custody/listing.json" \
  --write-private-map "$custody/review-register.json"
```

The register distinguishes incomplete listings, same-length candidates and files whose length is unique within this inventory. A unique length rules out byte equality with the other listed media. Equal lengths need checksums. Original bytes and rights stay separately unresolved. After verification, the full per-job register names exact duplicate batches while keeping their custody histories separate.

## Bind the copy to a source

Before accessing production, obtain the owner's approval for the named volume and directory, the frozen inventory, the private Mac destination, source CPU/read budget, maximum transferred original bytes and any incremental provider charge. Verify the billing period and mount on the approved provider account. Use a FileVault-protected local directory outside Git, cloud-synced folders, shared folders and web roots. Keep at least twice the source payload plus filesystem overhead free. Confirm that access to the source manifest and media is limited to the custodian. An existing public media bucket is unsuitable as a private staging destination.

The source scanner is standalone Python. After approval, run it over the provider's authenticated noninteractive SSH connection. The example assumes a locally configured, provider-verified OpenSSH target for the intended service. Use a key already registered to the intended Railway account. The service's generated domain or service instance ID is the SSH user on the documented Railway SSH host. Verify the server host key before running a private scan. Confirm the physical staging path from the service's existing mount. [Railway SSH](https://docs.railway.com/cli/ssh) SSH reads the script on stdin and sends the checksum JSON to the Mac on stdout. No scanner, archive, temporary file or bytecode is written on Railway. Keep diagnostics on stderr. A changed file or directory, symlink, hard link, special file or byte-ceiling violation stops the scan.

```sh
umask 077
ssh -T "$verified_ssh_target" \
  'python -IB - --root /app/storage/data/staging --max-bytes 294727786 --execute' \
  < scripts/staging_source_snapshot.py > "$custody/source.json.partial" &&
  mv -n "$custody/source.json.partial" "$custody/source.json"
shasum -a 256 "$custody/source.json"
```

Use a new source-reference path. Check the exit status and retain the digest of the exact original reference in the private approval record. If a source-side shell or verified allowance is unavailable, keep the existing listing and hold the transfer. A listing of paths and sizes cannot substitute for this source hash.

## Stream and restore after approval

The existing sync credential authenticates the HTTPS reader. Load it through the existing operator credential mechanism. The client uses only GET, refuses redirects and unexpected response framing, and checks the live listing before and after the transfer. It streams into private temporary files on the Mac and installs each file only after validating its size and source SHA-256.

```sh
python -m scripts.quarantine_staging --listing "$custody/listing.json" \
  --source-checksums "$custody/source.json" --source-sha256 "$approved_digest" \
  --destination "$custody/backup" --max-transfer-bytes 294727786 --execute

python -m scripts.quarantine_staging --listing "$custody/listing.json" \
  --source-checksums "$custody/source.json" --source-sha256 "$approved_digest" \
  --destination "$custody/backup" --restore-to "$custody/restore-one" --execute
```

The transfer ledger reserves each file's entire length before fetching. Interrupted requests consume that reservation. Resume with identical inventory, reference, origin and budget. The client rehashes and reuses completed files. If the budget or inventory changes, retain the partial copy and revisit the approval. The payload budget excludes network headers, inventory requests and provider CPU. A second restore uses the Mac copy and independently checks the original manifest. A failed restore produces no verification receipt and the source stays in place.

Check `backup/verified.json`, `backup/custody-review.json` and `restore-one/verified-restore.json`. Keep the source and its captured approval in private storage. No part of this procedure marks a queue processed, deletes a batch, registers a photo, grants a public right, or restores over the production volume. A single Mac volume and a separate directory provide a restore test; an independently protected second storage device provides additional failure isolation.

At the published Railway egress rate of $0.05/GB, 294,727,786 bytes is about $0.015 before overhead. Included capacity depends on the workspace's billing period and consumption. Provider volume snapshots, R2 catalog backups and the staged directory have different coverage. [Railway resource pricing](https://docs.railway.com/pricing/plans) · [Railway usage](https://docs.railway.com/cli/usage)
