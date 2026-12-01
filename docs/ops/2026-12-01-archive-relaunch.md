# Archive relaunch decisions, December 1

## OD-020 · One hosted photo intake

The hosted archive accepts new originals through the reviewed batch uploader when the release switch is open. Legacy Compare, Estimate, streaming and back-image submissions stop before multipart parsing. The local-development tools can still exercise their existing workflows when the switch is open. Existing results and staged bytes remain available under their existing permissions. A separate maintenance toggle for each tool would recreate the incident.

Railway was serving main `7c466f18`. At 12:36 p.m. Eastern the authenticated staging listing contained 364 batches and 728 files totaling 294,727,786 bytes. The prior inventory recorded 350 batches. The live volume reported 32 MB free. A read-only PostgREST count found zero pending-upload rows and 1,127 photos. Health reported 980 photos in the volume catalog. All 15 sidecars with modification times after 07:21 UTC November 30 carried the legacy Compare marker. This modification-time selection and the net change of 14 batches use different boundaries. No ownership or permission can be inferred from those fields.

The connected Railway project listed production only. Its web volume listed zero Railway backups and zero schedules. Other backup systems require separate verification. Keep provider rehearsal, backup/restore, backlog review and production release approval open.

## DD-020 · Reach the first photograph on a phone

Keep the archive search in view and put collection, photo side, sort, decade and topic inside one keyboard-operable filter disclosure. Submit a normal GET in the current archive. Scope filter counts to the browsable catalog and remove the current tag or decade when its filter is toggled. Only anchors on active confirmed identities contribute to the gallery's identified-face count. Candidate face references on a confirmed person still need review.

In read-only Chromium on the deployed gallery, the first card began at y=1,050 on a 390 × 850 viewport and y=364 at 1280 × 850. Eighteen decade and tag controls preceded it. The gallery, People, Collections and collection detail can reuse the shared mobile navigation. Separate hardcoded navigation and URL builders had dropped archive and filter context.
