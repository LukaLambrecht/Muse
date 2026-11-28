#!/usr/bin/bash


# Run Muse in a single command,
# including the activation of the virtual environment


# work from the directory of this script, wherever it is called from
cd "$(dirname "$(readlink -f "$0")")"

# activate virtual environment
source venv-muse/bin/activate

# start Muse
# (any arguments are passed on, e.g. ./muse.sh -m web --host all)
python muse.py "$@"
