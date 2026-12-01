# Resume the private photo research candidate

The verified product is commit `99ef055d750d779076c5b13c34290dd614ab37be`, tree `10d8a5e516a6ee5795c2c06736248d44835abc81`. The draft branch includes the November recovery, quarantine, and provider checks. Start with the newest local or pushed commit on `codex/archive-relaunch`. [Draft PR 15](https://github.com/NolanFox/rhodesli/pull/15) · [Product and research results](../assessments/2026-12-01-private-photo-research.md)

1. Open the existing `~/rhodesli-worktrees/archive-relaunch` worktree. Run `git status -sb`, `git log -6 --oneline` and `git ls-remote origin refs/heads/codex/archive-relaunch`. Preserve concurrent changes. Push only to the draft branch.
2. On the Mac, open the launcher in `~/Rhodesli-Practice/Dumas-Museum-Portraits` or `~/Rhodesli-Practice/Cleveland-Historical-Photographs`. The Dumas album contains a pending transcription on the son’s historical photograph. Its saved crop shows the upper-right ink. An earlier practice crop is explicitly rejected. The main checkout’s **Open Private Curator.command** opens the separate personal workspace.
3. Read `~/rhodesli-worktrees/relaunch-evidence-20261201/last-mile/README.md` and `verification.txt`. The exact product passed 6,274 app, 58 Chromium and 723 ML tests. Target new work directly. The preceding retained-upload and publication rehearsals are in the sibling `continued` folder.
4. The four-case source-grounding trial saves one row per completed inference in `last-mile/historical-questions.json`. Read its length and the raw excerpts before repeating any inference. The separate translation trial already completed. At the initial checkpoint, the model had treated the bare occupation “retired captain” as an event. The exact-quotation filter admitted the wording. A quoted fragment alone does not establish its category.
5. To replay a missing case, run the command below from that worktree. Choose the missing case name among `mounted-verso-rank`, `recto-sitter`, `recto-left` and `verso-uncertain`. Omitting `--execute` only validates the source. The CLI uses the existing local model, has no provider calls, and writes one JSON line per case to stdout. [Pinned public museum manifest](https://apicollections.parismusees.paris.fr/iiif/320026960/manifest)

```sh
~/rhodesli/venv/bin/python -m scripts.rehearsals.archive_album.catalog_language \
  ~/rhodesli-worktrees/relaunch-evidence-20261201/last-mile/ph4998-manifest.json \
  --task questions --case recto-left --execute
```

The public site still needs a separate release decision. Keep the existing production backup, custody and provider gates. The four excerpts are from one museum object. Historical identity retrieval and family-photo identification need a separately authorized, human-verified evaluation corpus.
