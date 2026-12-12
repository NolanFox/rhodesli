# OD-016 · Volume backup retention and recovery

Decision recorded 2026-12-12 for review.

Container startup uploads and reads back a new generation. It never runs retention.
The same behavior is available to operators with `--upload-only`. The default CLI
invocation is a dry run. Reserve `--execute` for an explicit operator decision to
upload, verify and prune expired history. Do not schedule that flag.

Keep the flushed generation and manifest SHA-256 receipt outside the bucket.
A restore reports `pinned: true` only when it matched the supplied digest.
An unpinned manifest cannot detect a coordinated rewrite of files and hashes.
Both registries require the reader schema, even for historical daily sets.
Recover incompatible legacy formats separately without replacing the live registry.

Storage timestamps constrain expiry when available. Bare key and size listings
cannot establish elapsed time between machines. Manual retention skips timestamped expiry
unless two prior generations remain inside the calendar window. It also protects
recent local writes. With skew
or concurrent writers, older names can still represent recent uploads. Use
`--upload-only` when listings lack reliable times or writers overlap.

## Local copies and legacy daily sets

Startup and sync push retain all backup history and warn about its size.
For manual review on a quiescent volume, run
`python scripts/local_backup_history.py --data-dir DIR --group auto_backups --keep 5`.
Use `--group bak` for numbered copies. The default previews candidates.
Inspect the surviving copies before adding `--execute`. The tool groups flat
timestamped sets by their file names and numbered backups by their base names.
It leaves unmanaged directories and unnumbered files alone. Retention by count
does not verify local file contents.

The legacy daily command now requires a mode. Use `--dry-run` for local validation
or `--upload-only` for a new, read-back verified set. Reusing a UTC day is refused.
Only `--prune` uploads a new daily set and expires older daily keys after verification
and receipt delivery. Never schedule destructive modes. If interrupted during upload,
inspect the incomplete day separately and use the generation writer for a retry.
