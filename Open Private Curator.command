#!/bin/zsh
# Launch the local family desk from Finder using the project's installed environment.
set -eu
cd -- "${0:A:h}"
candidate_python="$PWD/venv/bin/python"
if [[ ! -x "$candidate_python" ]]; then
    git_directory="$(git rev-parse --git-common-dir)"
    candidate_python="${git_directory:A:h}/venv/bin/python"
fi
if [[ ! -x "$candidate_python" ]]; then
    print -u2 "Set up the project's Python environment first. See the Quick Start in README.md."
    read -r "?Press Return to close."
    exit 1
fi
curator_workspace="${RHODESLI_CURATOR_WORKSPACE:-$HOME/Library/Application Support/Rhodesli/Curator}"
umask 077
export RHODESLI_SKIP_DOTENV=1 DATA_SOURCE=json STORAGE_MODE=local HF_HUB_OFFLINE=1 NO_ALBUMENTATIONS_UPDATE=1
print "Copy the local access key below into the browser. Press Control-C here when finished."
exec "$candidate_python" -m scripts.private_curator \
    --workspace "$curator_workspace" --port 0 --open-browser --execute
