#!/usr/bin/env bash

# Install script for Muse.
# Creates the virtual environment (if needed) and installs/updates all requirements.
# Safe to re-run, e.g. to update yt-dlp.
# Usage: ./install.sh [--recreate]
#   --recreate: delete the existing virtual environment and build it from scratch.

set -euo pipefail

# work from the directory of this script, wherever it is called from
cd "$(dirname "$(readlink -f "$0")")"
VENV=venv-muse

# check system dependency that pip cannot install
if ! ldconfig -p | grep libmpv > /dev/null; then
    echo "ERROR: libmpv not found." >&2
    echo "On Debian/Ubuntu, install it with: sudo apt install libmpv2" >&2
    exit 1
fi

# optionally start from scratch
if [[ "${1:-}" == "--recreate" ]]; then
    echo "Removing existing virtual environment..."
    rm -rf "$VENV"
fi

# create virtual environment if needed
if [[ ! -d "$VENV" ]]; then
    echo "Creating virtual environment in $VENV..."
    python3 -m venv "$VENV"
fi

# install/update requirements
"$VENV/bin/pip" install --upgrade pip
"$VENV/bin/pip" install --upgrade -r requirements.txt

echo "Done. Run ./muse.sh to start Muse."
