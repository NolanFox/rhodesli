#!/usr/bin/env bash
# Keep the historical entry point routed to the inventory-only command.
set -euo pipefail

script_dir="$(cd "$(dirname "$0")" && pwd)"
exec python3 "$script_dir/process_uploads.py" "$@"
