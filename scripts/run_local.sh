#!/bin/sh
set -eu
TASK_ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
TASK_PYTHON=${BDA_PYTHON:-"$TASK_ROOT/.venv/bin/python"}
if [ "$(uname -s)" = "Darwin" ]; then
    TASK_OMP=$("$TASK_PYTHON" -c 'import sklearn; from pathlib import Path; print(Path(sklearn.__file__).parent / ".dylibs")')
    export DYLD_LIBRARY_PATH="$TASK_OMP${DYLD_LIBRARY_PATH:+:$DYLD_LIBRARY_PATH}"
fi
exec "$TASK_PYTHON" "$TASK_ROOT/main.py" "$@"
