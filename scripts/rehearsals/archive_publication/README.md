# Synthetic archive publication rehearsal

Run one synthetic scan through the same job ID from browser intake to its processed queue receipt. The runner checks the original hash, PostgreSQL receipt reads after withholding the fixture's local mirror, staged preview and download, a separate-root restore, publication retry, and Chromium decoding of the new image, its region crop and an existing image. It also checks that publication kept the existing catalog row and staged original.

## Requirements

Use the project Python environment and the exact versions in `requirements-extra.txt`. Chromium must already be installed for this Playwright release. Use Node 24 and an existing `node_modules` with the locked packages. If you have the package tarballs cached locally, prepare a dependency directory offline.

```sh
deps="$(mktemp -d)"
package_dir=scripts/rehearsals/archive_publication
cp "$package_dir/package.json" "$package_dir/package-lock.json" "$deps/"
(cd "$deps" && npm ci --offline --ignore-scripts --no-audit --fund=false)
```

## Run

From the candidate checkout, with the project Python environment active:

```sh
run_parent="$(mktemp -d)"
python -m scripts.rehearsals.archive_publication.run \
  --node-modules "$deps/node_modules" \
  --output "$run_parent/run" \
  --execute
```

The output directory must be new and outside Git. Each run launches disposable PGlite, an application server and an object server bound to loopback. It uses the archive's migrations, a local adapter for the Supabase client shape, the actual staged-download API and client, a deterministic region fixture, and a local create-only object store. The runner clears inherited provider settings and blocks external socket access and browser requests. The directory contains synthetic working files and a concise `continuity-receipt.json`.

Run from a clean committed candidate to tie verification to its recorded checkout SHA. The receipt also identifies a tracked patch by SHA-256 when one is present. This rehearsal uses local adapters for Supabase HTTP and R2, and a fixture detector. Production release still requires the authorized provider rehearsal and restore evidence.
