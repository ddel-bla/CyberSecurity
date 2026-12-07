#!/bin/bash
# Vaccine test suite (make test). Runs on the HOST and drives the scanner
# container against the vulnerable web target. Each check prints PASS or FAIL;
# the exit code is the number of failures.
#
# Scan output is captured to a host file and grepped there, so nothing from the
# tool's output is ever re-parsed by a shell (its lines contain quotes).
set -u

SC=vaccine_scanner
WEB=http://web:8000
OUT=$(mktemp -d)
trap 'rm -rf "$OUT"' EXIT

pass=0; fail=0
ok() { echo "  PASS  $1"; pass=$((pass + 1)); }
ko() { echo "  FAIL  $1"; fail=$((fail + 1)); }
check() { if "${@:2}" >/dev/null 2>&1; then ok "$1"; else ko "$1"; fi; }

# scan FILE args... : run vaccine, capture stdout+stderr to $OUT/FILE, return rc
scan() { local f="$1"; shift; docker exec "$SC" vaccine "$@" >"$OUT/$f" 2>&1; }
has()  { grep -qE "$2" "$OUT/$1"; }                 # has FILE PATTERN (host file)
injson() { docker exec "$SC" grep -qE "$2" "$1"; }  # injson CONTAINERFILE PATTERN

echo "== setup"
for _ in $(seq 1 30); do
    docker exec "$SC" python3 -c "import urllib.request;urllib.request.urlopen('$WEB/',timeout=2)" >/dev/null 2>&1 && break
    sleep 1
done
check "scanner reaches the web target" docker exec "$SC" python3 -c "import urllib.request;urllib.request.urlopen('$WEB/',timeout=2)"
# wait until the MySQL backend answers (first boot initialises the database)
for _ in $(seq 1 60); do
    docker exec "$SC" python3 -c "import urllib.request;b=urllib.request.urlopen('$WEB/mysql/product?id=1',timeout=3).read();import sys;sys.exit(0 if b'Laptop' in b else 1)" >/dev/null 2>&1 && break
    sleep 2
done

echo "== options and errors"
check "-V shows the version"                docker exec "$SC" sh -c "vaccine -V | grep -q 'vaccine 1.0'"
check "a non-http URL is refused"           sh -c "! docker exec $SC vaccine ftp://x 2>/dev/null"
scan err_noparams "$WEB/"
check "a URL without parameters is refused"  has err_noparams "no parameters"
scan err_nodata -X POST "$WEB/sqlite/login"
check "POST without --data is refused"       has err_nodata "needs --data"

echo "== SQLite target (GET, numeric)"
scan sqlite "$WEB/sqlite/product?id=1" -o /tmp/sqlite.json; rc=$?
sed 's/^/      /' "$OUT/sqlite"
check "injection reported (exit 0)"         test "$rc" -eq 0
check "engine detected as SQLite"           has sqlite "engine: SQLite"
check "error-based detected"                has sqlite "error-based"
check "boolean-based detected"              has sqlite "boolean-based"
check "UNION-based detected"                has sqlite "UNION-based"
check "tables found (users)"                has sqlite "tables:.*users"
check "admin password dumped"               has sqlite "S3cr3t_P4ss!"
check "storage file created"                docker exec "$SC" test -f /tmp/sqlite.json
check "storage file is valid JSON"          docker exec "$SC" python3 -c "import json;json.load(open('/tmp/sqlite.json'))"
check "storage marks it vulnerable"         injson /tmp/sqlite.json '"vulnerable": true'

echo "== MySQL target (GET, numeric, time-based)"
scan mysql "$WEB/mysql/product?id=1" -o /tmp/mysql.json; rc=$?
sed 's/^/      /' "$OUT/mysql"
check "injection reported (exit 0)"         test "$rc" -eq 0
check "engine detected as MySQL"            has mysql "engine: MySQL"
check "time-based blind detected"           has mysql "time-based"
check "admin password dumped"               has mysql "S3cr3t_P4ss!"

echo "== POST login (SQLite, string context)"
scan post -X POST --data "username=admin&password=x" "$WEB/sqlite/login" -o /tmp/post.json; rc=$?
sed 's/^/      /' "$OUT/post"
check "POST injection reported (exit 0)"    test "$rc" -eq 0
check "a POST parameter is flagged"         has post "error-based|boolean-based"

echo "== a non-injectable parameter"
scan none "$WEB/sqlite/product?foo=1" -o /tmp/none.json; rc=$?
check "no injection found (exit 2)"         test "$rc" -eq 2
check "reported as not vulnerable"          has none "no injection found"

echo "== bonus"
scan ua --user-agent "Mozilla/5.0 pentest" "$WEB/mysql/product?id=1"
check "custom --user-agent still works"     has ua "VULNERABLE"
check "default storage file is created"     docker exec "$SC" sh -c "cd /tmp && rm -f vaccine_results.json && vaccine '$WEB/sqlite/product?id=1' >/dev/null; test -f vaccine_results.json"
docker exec "$SC" sh -c "rm -f /tmp/h.json; vaccine -o /tmp/h.json '$WEB/sqlite/product?id=1' >/dev/null 2>&1; vaccine -o /tmp/h.json '$WEB/mysql/product?id=1' >/dev/null 2>&1"
check "storage keeps a history (2 runs)"    docker exec "$SC" python3 -c "import json,sys;sys.exit(0 if len(json.load(open('/tmp/h.json')))==2 else 1)"

echo
echo "$pass passed, $fail failed."
exit "$fail"
