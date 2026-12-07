#!/bin/sh
set -eu

# Build the patched binaries once so the manual can offer them.
sh /rev/bonus/patch.sh /rev/binary /rev/bonus/patched >/dev/null 2>&1 || true

echo "Reverse me — evaluation environment"
echo "Open the manual at http://localhost:8000"
exec python3 /rev/tester/server.py
