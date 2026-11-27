#!/usr/bin/env bash
set -e

root="$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
python="$root/.venv/bin/python"
if [[ ! -x "$python" ]]; then
    python=python3
fi
exec "$python" "$root/scripts/dev.py"
