# Volume and provenance checks · December 11

**Keep the upload pause.** Three issues remain open. The host volume needs a current inventory, a successful restore count can conceal corruption, and both photo writers can lose a documented date in the local projection experiment. Nothing was read from or written to a production service.

## Capacity

The December 9 dashboard observation in the [corrected volume note](VOLUME_NOTE_SONNET.md) left 4.3 MB on the web service volume. That historical arithmetic assumes decimal MB. No live filesystem attribution is available.

Run `python inventory.py /path/to/local/checkout` from this directory. The local census counts regular files by inode, skips symlinks and reports allocation in 512-byte block units. It reads file metadata only. No entries were skipped here. Filesystem sharing, sparse files and compression limit interpretation of allocated bytes.

| Local category | Files | Logical bytes | Allocated bytes | Files over 4.3 MB |
|---|---:|---:|---:|---:|
| Five snapshot inputs | 5 | 18,316,284 | 18,325,504 | 1 |
| Additional copies by filename | 20 | 33,297,954 | 33,341,440 | 2 |
| Backup folders | 10 | 6,795,217 | 6,819,840 | 0 |
| Other data | 42 | 4,534,986 | 4,624,384 | 0 |
| All data | 77 | 62,944,441 | 63,111,168 | 3 |
| Raw photo directory | 1,147 | 2,601,070,173 | 2,603,401,216 | 203 |
| Separate uploads directory | 6,979 | 14,703,486 | 38,039,552 | 0 |
| Local crops | 3,606 | 86,380,128 | 93,630,464 | 0 |

The last three rows are separate local trees. Their production placement and retention differ. One new copy of the local five-file set would exceed the old headroom by 14,016,284 bytes. Temporary writes can require space for both old and new versions at once. No file is identified as safe to delete. A future authorized investigation should measure the mounted filesystem and its directories together, including upload staging, temporary copies, retained backups and raw files. Confirm restore coverage before considering retention changes.

## Synthetic restore

From the repository root, with application secrets absent and the project environment active, run

```sh
PYTHONPATH=. PYTHON_DOTENV_DISABLED=1 RHODESLI_SKIP_DOTENV=1 python docs/experiments/photo-intel-2026-12-08/phase4/reliability/local_probe.py
```

The probe calls the real startup backup and restore functions with an in-memory object transport and temporary synthetic files. The five inputs are identities, photo index, embeddings, date labels and photo locations. Each case restores into a fresh directory.

| Condition | Reported restored | Byte-identical to input |
|---|---:|---:|
| Intact | 5 | 5/5 |
| One truncated object | 5 | 4/5 |
| One absent object | 4 | 4/5 |

The synthetic annotations and proposals were absent in all restores. The experiment does not test credentials, object retention, the source database, or actual disaster recovery. Require a generation-specific manifest with exact membership, lengths and hashes, verify into a temporary location and test application reads before replacing anything.

## Date round trip

The probe sends six synthetic records through the actual single and batch photo and date-label projections, serialized through a local JSON adapter, then reloads with the Postgres registry loader and date-label reader. It compares raw fields, resolved date, bounds, source, conflicts and device timestamp. These are deterministic examples, not a random sample.

| Input | Read-back from each writer |
|---|---|
| Documented 2003 plus device timestamp | Unknown, timestamp missing |
| No date | Unknown, preserved |
| Reviewed estimate 1935 with 1930–1940 interval | Estimate and interval preserved |
| Documented range 1920–1927 | Unknown |
| Device timestamp only | Capture still unknown, timestamp missing |
| Documented 1952 and conflicting estimate | Only 1935 estimate remains, conflict gone |

Only 2/6 examples round trip intact on each path. The projection omits photo-level date fields. Date labels alone cannot preserve precedence. See the [write path inventory](WRITE_PATHS_GEMINI.md). Preserve human values, bounds and provenance separately from scan metadata and estimates across schema, both writers and every loader. Require exact replay including the conflict before any migration.

**DATE-META-POSTGRES remains blocked.** The local image pull stalled in the credential helper. No container was created. A temporary JSONB transport would test serialization only. Schema, constraints, policies, transaction behavior and live persistence remain unverified.
