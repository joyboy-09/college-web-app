#!/usr/bin/env bash
# Launch the same Python/SQLite application on Android through Termux.
set -euo pipefail
project_dir="$(cd -- "$(dirname -- "$0")" && pwd -P)"
container=campusfolio-python312
if ! command -v pkg >/dev/null; then
    echo "Open this launcher in Termux on Android." >&2
    exit 1
fi
if ! command -v proot-distro >/dev/null; then
    pkg install -y proot-distro
fi
installed="$(proot-distro list --quiet)"
if ! grep -Fxq "$container" <<< "$installed"; then
    proot-distro install --name "$container" python:3.12-slim
fi
# Keep the database in Termux's private home, even if the code is in Downloads.
data_dir="$HOME/.local/share/campusfolio"
mkdir -p -m 700 "$data_dir"
exec proot-distro login --bind "$project_dir:/opt/campusfolio" \
    --bind "$data_dir:/var/lib/campusfolio" --work-dir /opt/campusfolio \
    --env CAMPUSFOLIO_DATA=/var/lib/campusfolio "$container" -- \
    /bin/sh -c 'set -e
        /usr/local/bin/python -m pip install --disable-pip-version-check -r requirements.txt
        echo "Open http://127.0.0.1:8000 in Chrome on this phone after the server starts."
        exec /usr/local/bin/python app.py "$@"' campusfolio "$@"
