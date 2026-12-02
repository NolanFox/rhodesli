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

Run from a clean committed candidate to tie verification to its recorded checkout SHA. The receipt also identifies a tracked patch by SHA-256 when one is present. This option uses local adapters for Supabase HTTP and R2 and a fixture detector.

## Native PostgreSQL, PostgREST and S3 rehearsal

The native option runs the same browser workflow with the `supabase-py` and `boto3` clients against disposable PostgreSQL, PostgREST and SeaweedFS services. It checks the same-job receipt, verifies direct anonymous and authenticated RPC and receipt-read denials, compares HTTP 412 and preserved bytes after a conditional write, and verifies that conflicting object or catalog contents cannot replace the original. It also interrupts the worker after real object creation, confirms its queue and catalog remain unadvanced, and resumes the same publication against the existing bytes. It uses a fixture login and region detector.

Prepare the binaries outside the checkout. The tested packages for Intel macOS are below. Verify downloaded archives against these digests before extracting. The PostgREST digest records the tested GitHub release asset, whose release metadata predates published digests.

| Package | Archive digest |
| --- | --- |
| [PostgreSQL 16.16 npm package](https://www.npmjs.com/package/@embedded-postgres/darwin-x64/v/16.16.0-beta.19) | SHA-512 (base64) `LQrE7tMRfnoDLVRytpG31ExH6HeOYpbeujH/2f6TVoph/3fZdHlFrwJefjxHWDQNJmHob8/vRkpy/uxPQ3NKXA==` |
| [PostgREST 11.2.2 macOS x64](https://github.com/PostgREST/postgrest/releases/tag/v11.2.2) | SHA-256 `6013b31d3e6bc9b1468ad9699f89da1cb2e868513c02c5aa6e2740cb91c4d502` |
| [SeaweedFS 4.55 macOS amd64](https://github.com/seaweedfs/seaweedfs/releases/tag/4.55) | SHA-256 `8dcd08c745157fc11a4c066e5f34968736495a4ab1ed252b690652be697faea4` |

Use the project environment with the dependencies in `requirements-extra.txt`, plus `supabase==2.28.0`, `postgrest==2.28.0`, `PyJWT==2.11.0`, and `boto3==1.42.42`. Chromium must already be installed. The native runner does not need Node, a Docker daemon or provider credentials.

```sh
run_parent="$(mktemp -d)"
python -m scripts.rehearsals.archive_publication.run_native \
  --postgres-directory "$deps/postgres/package/native" \
  --postgrest "$deps/postgrest" \
  --seaweed "$deps/weed" \
  --output "$run_parent/run" \
  --execute
```

On Intel macOS, the runner supplies PostgreSQL's bundled `libpq` to the PostgREST process. It binds its services to IPv4 loopback and strips inherited provider credentials and proxy settings. It disables SeaweedFS telemetry and permits only loopback requests from the browser and Python. The output contains synthetic fixture files, local service logs and `native-continuity-receipt.json`.

Production release still requires the authorized hosted provider rehearsal and restore evidence. SeaweedFS exercises the S3 protocol on loopback. The hosted Cloudflare R2 and Supabase gateway configuration remain outside this rehearsal.
