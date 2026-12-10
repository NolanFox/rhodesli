# Rhodesli volume capacity: evidence note (read-only, local only)

Date: 2026-12-10. Method: read-only reads of the main checkout (main checkout) and the photo-intel-2026-12-08 worktree. No production, Railway, Supabase or network contact. No personal data included. Paths below are relative to the rhodesli repo unless noted.

> **Coordinator correction (2026-12-10, after this note was written):** the 495.7/500 MB figure does come from a source outside this repository: the owner's Dec 9 infrastructure audit (private work log) read the Railway dashboard and recorded the **web service persistent volume at 495.7/500 MB (~99.1%)**, plus a Dec 4 production compare-upload `ENOSPC` error in Sentry and two disk errors in the Dec 5 weekly report. So it is the Railway volume, not the Supabase database quota. The note's other findings stand.

## 0. Headline findings
- The "495.7 of 500 MB" figure was NOT found in any local doc (grep of docs/, root md files, tasks/, worktree BACKLOG, fox-genealogy prompts/inbox/continuation: zero hits for "495.7"). Its origin is unverified.
- The only documented volume size is **433 MB** (docs/ops/VOLUME_INVESTIGATION_85b.md, "Railway volume mounted at /app/storage is only 433MB total", dated 2026-03-03). A 500 MB ceiling matches the **Supabase free-tier DB quota** (docs/BACKLOG.md:58 OPS-002 "Keep DB comfortably < 500 MB"; docs/assessments/session-163-assessment.md:14 "DB 1,309 MB >> 500 MB limit"; docs/prds/064_gedcom_history_storage_redesign.md:74 R4) at least as plausibly as it matches the Railway volume. Whoever reported 495.7/500 must say which resource it was (Railway volume metric vs Supabase DB size). The volume may also have been resized since March (unknown).
- Local backup/restore tooling exists, but I found no doc recording a successful restore test.

## 1. What lives on the volume and what grows at runtime
Layout: Railway single-volume mode, STORAGE_DIR=/app/storage, containing data/ and raw_photos/ (core/config.py:32-39; Dockerfile:64-72, 94-100; docs/OPERATIONS.md:46-56 shows /app/data and /app/raw_photos as volume).
Seeding: data/ is baked into the image at /app/data_bundle and copied to the volume on first deploy only (Dockerfile:64-67; CMD at Dockerfile:104 runs scripts/init_railway_volume.py then app/main.py). Image copy is not a current backup (stale as of last deploy, docs/prds/027_data_migration.md recovery table ~lines 62-75).
Core files: identities.json, photo_index.json, embeddings.npy, date_labels.json, photo_locations.json (scripts/backup_volume_to_r2.py BACKUP_FILES list, ~line 39), plus annotations, relationships, comparison_results.json, audit_log.json, proposals.json etc. (local data/ listing).
Growth paths, with code:
- Backup snapshot dirs data/backups, data/auto_backups, data/cleanup_backups: historically the biggest consumer, 346.77 MB across 515 files = 82% of the volume (VOLUME_INVESTIGATION_85b.md "Root Cause" table). Now pruned at startup: keep 2 / 3 / 3 (app/main.py ~1376-1393).
- Per-file .bak.<timestamp> copies: pruned to 1 per type at startup (app/main.py ~1370-1373, app/sync_routes.py:544 _prune_bak_files, default 3).
- data/staging/<job_id> and data/uploads/: user upload jobs; staging cleaned after 1 hour unless job pending/staged (app/main.py ~1292-1345), upload job dirs after 24 h (~1396-1405). Uploads of unprocessed photos persist until the owner's local pipeline runs (docs/PHOTO_WORKFLOW.md:66).
- raw_photos/ on volume: upload originals (app/main.py serve_photo route ~1428; core/config.py:39). In production, photos/crops primarily live in R2 (STORAGE_MODE=r2, Dockerfile:98; docs/prds/027_data_migration.md "Cloudflare R2" table), so volume growth here depends on uploads that are not yet offloaded (unverified).
- comparison_results.json (+ .lock): written on every compare; app already tolerates ENOSPC by keeping results in memory (docs/ops/VOLUME_INVESTIGATION_85b.md fix 5).
- Stale .tmp and .lock files: cleaned at startup (app/main.py ~1352-1360, 1410-1417).
- Regenerable/derived JSON that lives alongside: photo_search_index.json, face_alignments.json, co_occurrence_graph.json, fader_embeddings.npy, *.preflight, *.repair_log (present in local data/; whether each is written on the volume in production is unverified).
Important monitoring caveat: /health used to report root-FS stats (3 TB) and hid the full volume for months (VOLUME_INVESTIGATION_85b.md; docs/roadmap/CLAUDE_OPUS_EVALUATION_2026-03.md:318). Since then app/main.py ~1269-1282 logs volume usage and warns under 50 MB free; /health has a disk.volume block and GET /api/admin/disk-usage (app/admin_routes.py:215) lists consumers.

Local proxy sizes (NOT the production volume; developer checkout): data/ 60 MB total; embeddings.npy 14 MB; embeddings.bak.1774934424 12 MB; embeddings_local_backup.npy 12 MB; data/backups 4.5 MB; cleanup_backups 2.0 MB; identities.json 1.9 MB; photo_index.json 688 KB; raw_photos 2.4 GB (local archive, mostly R2 in prod); uploads 36 MB; app/static/crops 89 MB. Takeaway: live JSON/npy data is small (tens of MB); on the volume, space pressure historically came from backups, .bak copies and uploads, not core data.

## 2. Origin of 495.7/500
Not found locally (see section 0). Latest documented volume state: 94.9% -> 8.2% used after Session 85b cleanup (433 MB total, 388 MB free), 2026-03-03. Related Supabase numbers: DB 1,309 MB over the 500 MB free limit in Session 163 (session-163-assessment.md:14), then target <=300 MB post-Session-164 and a monitor shipped (BACKLOG.md:58, scripts/supabase_monitor.py). Nothing newer than those exists locally. Action: ask the reporter for the source (screenshot/dashboard name) before treating this as a volume problem.

## 3. Existing backup/restore mechanisms
- R2 backup on every container start: scripts/init_railway_volume.py ~509-531 (_run_r2_backup) calls scripts/backup_volume_to_r2.py run_backup; uploads 5 critical files to R2 backups/YYYY-MM-DD/, keeps 7 days; skipped if no R2 write credentials; failures are non-fatal. Not a schedule: frequency equals deploys/restarts. Does NOT cover annotations, relationships, comparison_results, proposals, uploads, staging.
- Restore: scripts/restore_from_r2.py (--list, --date, --yes, --data-dir). No doc found showing it was ever executed against a real backup. Docs/prds/027 describes it as the Option A deliverable.
- Other R2 scripts: scripts/backup_to_r2.py, session156_r2_backup_* (GEDCOM sources/Supabase versions).
- Local/manual: scripts/backup_production.sh and backup_data.sh (local copies), docs/OPERATIONS.md section 5 (manual cp/tar; "Automatic: None yet" is stale given R2 startup backup), scripts/sync_from_production.sh/.py (pull production data to local via sync token).
- Git: data/ is baked into the image and tracked in repo; git bundle copies are stale (prd 027 table). docs/BACKLOG.md DATA-013: proposals.json JSON-only, no backup if volume lost.
- Supabase dual-write holds user-curated identities/annotations/GEDCOM (prd 027 recovery table). DATA-010 notes no automatic drift detection between volume JSON and Supabase.
- scripts/restore_from_backup.py is a Session 133 identity-field restore against Supabase, not a volume restore.
- Restore tested? None found. Treat as untested.
- .github/workflows/test.yml contains no backup job.

## 4. Options
(a) Read-only inventory (free, owner or an owner-approved session runs it; I did not run these):
 - Open Railway dashboard volume metrics to see which resource and what size/limit; confirm whether 495.7 is volume or Supabase.
 - GET /health (disk.volume.used_pct, free_mb) and /api/admin/disk-usage (admin/sync-token) for a per-directory breakdown; or `railway run -- du -sh /app/storage/data/* /app/storage/raw_photos` (OPERATIONS.md 6.4). Risk: none to data; the admin endpoints need credentials (owner). Cost: free.
 - Run `python scripts/restore_from_r2.py --list` (read-only) with R2 read env to confirm that daily backups actually exist. Free (R2 read).
(b) Safe backup before any change (free to low cost, owner credentials needed):
 - Pull production data locally first with scripts/sync_from_production.sh (read from prod) or tar the volume data via railway run; verify checksums; confirm R2 backups/<date>/ has the 5 core files. Then take a one-off copy of files NOT in the R2 set (annotations.json, relationships.json, comparison_results.json, proposals.json, uploads/staging) -- these are the real gaps. Restore-test into an empty local DATA_DIR, never into production.
(c) Reduce growth in code (free, code only, normal PR review; deploy is an owner step):
 - Tighten backup retention (backups keep 2, auto 3, cleanup 3; .bak keep 1) further or stop producing snapshot dirs on the volume since R2 holds dated copies.
 - Stop writing regenerable derived files (photo_search_index.json, co_occurrence_graph.json, fader_embeddings.npy, *.preflight/.repair_log) to the volume or rebuild on boot, after confirming in code which are volume-resident in production.
 - Add comparison_results.json size cap/rotation; offload processed uploads/raw_photos to R2 and delete local copies after confirmation.
 - Add the startup warning threshold as a percentage (currently only <50 MB free) and surface it in the existing Supabase monitor/alert path.
 Risk: pruning logic is the same code that removed files in 85b; require tests and a backup before deploy. Do not delete production data without owner approval.
(d) Capacity increase (owner decision, may cost money): resize the Railway volume (plan-dependent; billing impact unverified) or, if the figure is Supabase, move from free tier/compact the DB (Pro plan costs; BACKLOG OPS-002 prefers staying under 500 MB by design). Not free until the plan limits are checked; I did not check pricing.
Free: a, b (read/pull), c. Possibly paid: d.

## 5. Could not check
- Actual production volume size, usage, trend, or whether it is Railway or Supabase that hit 495.7/500 (no production/hosted contact, no CLI).
- Whether the volume was resized after March 2026 (433 MB figure is old).
- Contents of R2 (do daily backups exist; was restore ever tested) and R2 credentials on Railway.
- Which derived files and uploads are actually on the production volume; whether STORAGE_MODE=r2 offloads everything.
- Current plan limits/pricing for Railway volume or Supabase.
- I did not read all runtime write paths exhaustively (app/main.py is large; I sampled cleanup/staging/disk paths and the config); other writers (e.g. core/ingest_inbox.py, core/crop_faces.py) are only identified by grep, not reviewed.
- Line numbers marked "~" are approximate from sed ranges; confirm before citing externally.
