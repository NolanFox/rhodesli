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
cannot establish elapsed time between machines. Manual retention keeps the newest
prior timestamped generation by name and protects recent local writes. With skew
or concurrent writers, older names can still represent recent uploads. Use
`--upload-only` when listings lack reliable times or writers overlap.
