#!/bin/sh
set -eu

# Build the patched binaries once so the manual can offer them. Its output
# goes to the container log (docker logs reverse_me): if a check of patch.sh
# fails (sha256 or original bytes), the reason is visible there and in the
# manual's "patch.sh runs cleanly" test, instead of being hidden.
sh /rev/bonus/patch.sh || echo "patch.sh FAILED: the patched binaries are missing" >&2

echo "Reverse me - evaluation environment"
echo "Open the manual at http://localhost:8000"
exec python3 /rev/tester/server.py
