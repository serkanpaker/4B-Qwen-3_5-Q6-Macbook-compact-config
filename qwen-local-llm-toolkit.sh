#!/bin/sh
set -eu
SCRIPT_DIR=$(CDPATH= cd "$(dirname "$0")" >/dev/null 2>&1 && pwd)
# The shared toolkit menu includes the opt-in loopback tool-turn bridge.
exec python3 "$SCRIPT_DIR/toolkit.py" "$@"
