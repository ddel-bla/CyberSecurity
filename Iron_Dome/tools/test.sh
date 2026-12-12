#!/bin/bash
# Iron Dome test suite (make test). Runs inside the container, as root.
# Each check prints PASS or FAIL; the exit code is the number of failures.
set -u

LOG=/var/log/irondome/irondome.log
PIDF=/run/irondome.pid
DOCS=/home/user/documents
T=/opt/irondome
pass=0; fail=0

ok()   { echo "  PASS  $1"; pass=$((pass + 1)); }
ko()   { echo "  FAIL  $1"; fail=$((fail + 1)); }
check() { if "${@:2}" >/dev/null 2>&1; then ok "$1"; else ko "$1"; fi; }
mark() { MARK=$( { wc -l < "$LOG"; } 2>/dev/null || echo 0); }
since() { tail -n +$((MARK + 1)) "$LOG" 2>/dev/null; }
logged() { since | grep -qE "$1"; }     # a function: usable with check, not in sh -c
not()    { ! "$@"; }
wait_for() {   # wait_for SECONDS PATTERN: true when a new log line matches
    local i=0
    while [ "$i" -lt "$(( $1 * 2 ))" ]; do
        since | grep -qE "$2" && return 0
        sleep 0.5; i=$((i + 1))
    done
    return 1
}
wait_fast() {  # like wait_for, but looks every 0.1 s
    local i=0
    while [ "$i" -lt "$(( $1 * 10 ))" ]; do
        since | grep -qE "$2" && return 0
        sleep 0.1; i=$((i + 1))
    done
    return 1
}
cpu_max() {   # highest "NN% CPU" in the new [crypto] lines
    since | grep '\[crypto\]' | grep -oE 'at [0-9]+% CPU' | tr -dc '0-9\n' | sort -n | tail -1
}
expect()   { if wait_for "$2" "$3"; then ok "$1"; else ko "$1"; since | tail -3 | sed 's/^/        /'; fi; }
expect_no() { sleep "$2"; if since | grep -qE "$3"; then ko "$1"; since | grep -E "$3" | head -2 | sed 's/^/        /'; else ok "$1"; fi; }
daemon_pid() { cat "$PIDF" 2>/dev/null; }
stop_all()  { irondome --stop >/dev/null 2>&1; pkill -x irondome; sleep 0.5; }

stop_all
rm -rf /root/backup
$T/make_data.sh >/dev/null
[ -f /data/big ] || dd if=/dev/urandom of=/data/big bs=1M count=200 status=none

echo "== options and errors"
check "-h shows the help"                     sh -c 'irondome -h | grep -q -- --backup-interval'
check "-v shows the version"                  sh -c 'irondome -v | grep -q "irondome 1.0"'
out=$(su user -s /bin/sh -c 'irondome /tmp' 2>&1); rc=$?
check "refused when not root"                 sh -c "[ $rc -eq 1 ] && echo '$out' | grep -q 'must be run as root'"
out=$(irondome /nope 2>&1); rc=$?
check "a missing path is an error"            sh -c "[ $rc -eq 1 ] && echo '$out' | grep -q 'no such file'"
check "  ...and no daemon was started"        sh -c "! pgrep -x irondome"
check "--stop when not running is an error"   sh -c '! irondome --stop'
check "--read-limit 0 is refused"             sh -c '! irondome --read-limit 0 /tmp 2>/dev/null'

echo "== daemon"
mark
out=$(timeout 10 irondome "$DOCS" 2>&1); rc=$?
PID=$(daemon_pid)
check "starts and gives the prompt back"      sh -c "[ $rc -eq 0 ] && echo '$out' | grep -q 'started (pid'"
check "pid file written"                      test -n "$PID"
check "runs in the background"                kill -0 "$PID"
check "named irondome in ps"                  test "$(ps -o comm= -p "$PID")" = irondome
check "adopted by init (parent pid 1)"        test "$(ps -o ppid= -p "$PID" | tr -d ' ')" = 1
check "no controlling terminal"               test "$(ps -o tty= -p "$PID" | tr -d ' ')" = "?"
check "not a session leader (double fork)"    test "$(ps -o sid= -p "$PID" | tr -d ' ')" != "$PID"
check "a second instance is refused"          sh -c "irondome $DOCS 2>&1 | grep -q 'already running'"
check "log file in /var/log/irondome"         test -f "$LOG"
expect "start logged with the watched path"   3 "started .*watching: $DOCS"
check "memory limited to 100 MB (RLIMIT_AS)"  grep -q 'Max address space *104857600' "/proc/$PID/limits"

echo "== no false alarms"
mark
for i in 1 2 3; do echo "a new line of plain text $i" >> "$DOCS/report_$i.txt"; done
cp "$DOCS/budget.csv" "$DOCS/budget_copy.csv"
head -c 30000 /dev/urandom > "$DOCS/holidays.zip"        # compressed by nature
yes > /dev/null & Y=$!                                   # CPU hog, no crypto
cat "$DOCS"/*.txt > /dev/null
expect_no "normal work raises no alert"       6 "ALERT"
kill $Y

echo "== entropy"
mark
head -c 8000 /dev/urandom > "$DOCS/report_1.txt"
expect "file rewritten with random content"   5 "\[entropy\] $DOCS/report_1.txt: entropy [0-4]\.[0-9]+ -> [78]\.[0-9]+"
mark
openssl enc -aes-256-cbc -pbkdf2 -pass pass:x -in "$DOCS/report_2.txt" -out "$DOCS/report_2.txt.locked" && rm "$DOCS/report_2.txt"
expect "encrypted copy + original deleted"    5 "\[entropy\] $DOCS/report_2.txt -> report_2.txt.locked"
mark
mkdir -p "$DOCS/new_folder" && sleep 0.5 && head -c 6000 /dev/urandom > "$DOCS/new_folder/data.bin"
expect "new folders are watched too"          5 "new file $DOCS/new_folder/data.bin"
mark
mv "$DOCS/archive" "$DOCS/archive_2024"
expect_no "a folder renamed: its files are not new" 3 "ALERT"
mark
head -c 8000 /dev/urandom > "$DOCS/archive_2024/letter.txt"
expect "  ...and they keep their entropy"     5 "\[entropy\] $DOCS/archive_2024/letter.txt: entropy [0-4]\.[0-9]+ -> [78]"
rm -rf /tmp/moved_out; mv "$DOCS/archive_2024" /tmp/moved_out
mark
head -c 8000 /dev/urandom > /tmp/moved_out/keys.txt
expect_no "a folder moved out is no longer watched" 3 "moved_out|archive_2024"
rm -rf /tmp/moved_out
mark
$T/ransomware.sh "$DOCS/projects" >/dev/null
$T/ransomware.sh "$DOCS" 8 >/dev/null
expect "many files encrypted = ransomware"    8 "\[ransomware\] [0-9]+ files look encrypted"

echo "== cryptographic activity"
mark
timeout 8 sh -c 'openssl enc -aes-256-ctr -pass pass:x -pbkdf2 -in /dev/zero > /dev/null' &
expect "openssl encrypting at full speed"     8 "\[crypto\] pid [0-9]+ \(openssl\).*crypto tool"
wait
check "  ...one thread: at most 100% CPU"     test "$(cpu_max)" -le 100
mark
timeout 8 python3 -c 'import hashlib
while True: hashlib.sha256(b"x" * 65536).digest()' &
expect "a program hashing with libcrypto"     8 "\[crypto\] pid [0-9]+ \(python3\).*uses libcrypto"
wait
check "  ...one thread: at most 100% CPU"     test "$(cpu_max)" -le 100
mark
timeout 6 python3 -c 'while True: pass' &
expect_no "CPU use without cryptography: no alert" 6 "\[crypto\]"
wait

echo "== disk reads"
mark
python3 $T/disk_reader.py /data/big 7 direct &
expect "reading the disk at full speed"       8 "\[disk-read\] pid [0-9]+ \(python3\).*MB/s from disk"
wait
mark
cat /data/big > /dev/null
python3 $T/disk_reader.py /data/big 6 cached &
expect_no "reads served from the cache: not disk" 6 "\[disk-read\]"
wait

mark
python3 -c 'import time; time.sleep(4)' "fake
2026-01-01 00:00:00 ALERT [entropy] injected line" &
python3 -c 'import hashlib
while True: hashlib.sha256(b"y" * 65536).digest()' "x
2026-01-01 00:00:00 ALERT [crypto] injected" &
H=$!; sleep 6; kill $H; wait 2>/dev/null
check "a newline in a command line cannot fake a log line" not logged '^2026-01-01'

echo "== robustness"
mark
kill -HUP "$PID"; sleep 0.5
check "SIGHUP does not stop it"               kill -0 "$PID"
rm -rf "$DOCS/projects"; sleep 1.5
check "a watched folder removed: still running" kill -0 "$PID"
check "no unexpected error logged"            sh -c "! grep -q 'unexpected error' $LOG"
check "memory used under 100 MB"              sh -c "[ \$(awk '/VmHWM/{print \$2}' /proc/$PID/status) -lt 102400 ]"
mark
irondome --stop >/dev/null 2>&1
check "--stop stops it"                       sh -c "! kill -0 $PID"
check "  ...pid file removed"                 test ! -e "$PIDF"
expect "  ...stop logged"                     2 "stopped"
sleep 60 & S=$!; echo "$S" > "$PIDF"                     # left by a crash
check "--stop with a stale pid file kills nothing" sh -c "! irondome --stop && kill -0 $S"
kill "$S"; rm -f "$PIDF"

echo "== default path"
mark
irondome >/dev/null 2>&1
expect "without arguments it watches /home"   3 "watching: /home$"
kill -TERM "$(daemon_pid)"; sleep 1
check "SIGTERM stops it cleanly"              sh -c "test ! -e $PIDF && tail -1 $LOG | grep -q stopped"

echo "== bonus: incremental backups"
$T/make_data.sh >/dev/null
mkdir -p /root/backup/20000101-000000.partial               # interrupted backup
mark
irondome --backup-interval 5 "$DOCS" >/dev/null 2>&1
expect "first backup in ~/backup"             8 "backup /root/backup/[0-9-]+: [0-9]+ file\(s\) copied, 0 unchanged"
echo "changed" >> "$DOCS/notes.md"
mark
expect "second backup: only changes copied"   8 "backup /root/backup/[0-9-]+: 1 file\(s\) copied, [1-9][0-9]* unchanged"
snaps=( $(ls -d /root/backup/2* | tail -2) )
f=home/user/documents/budget.csv
check "unchanged file: same inode (hard link)" test "$(stat -c %i "${snaps[0]}/$f")" = "$(stat -c %i "${snaps[1]}/$f")"
f=home/user/documents/notes.md
check "changed file: a new copy"               test "$(stat -c %i "${snaps[0]}/$f")" != "$(stat -c %i "${snaps[1]}/$f")"
check "  ...with the new content"             grep -q changed "${snaps[1]}/$f"
check "copies keep the owner of the original" test "$(stat -c %U "${snaps[1]}/$f")" = user
check "an interrupted backup is cleaned up"   test ! -e /root/backup/20000101-000000.partial
check "latest points to the newest backup"    test "$(readlink /root/backup/latest)" = "$(basename "${snaps[1]}")"
check "the backups raised no disk-read alert" not logged 'disk-read'
mark
wait_fast 8 "backup /root/backup/[0-9-]+: "                # one has just ended
sleep 4.4      # the stop is applied at the next tick, when the next backup is due
check "stopped when a backup is due"          irondome --stop
check "  ...no backup reported as 'interrupted'" not logged interrupted
head -c 1G /dev/zero > "$DOCS/disk.img"                    # a backup of ~0.5 s
mark
irondome --backup-interval 5 "$DOCS" >/dev/null 2>&1
P=$(daemon_pid); B=
for i in $(seq 500); do B=$(pgrep -P "$P") && break; sleep 0.01; done
kill -STOP $B                       # paused: it is surely still in progress
kill -TERM "$P"; sleep 1.5          # the daemon stops and sends it SIGTERM...
kill -CONT $B                       # ...which ends it as soon as it resumes
for i in $(seq 50); do [ -e "$PIDF" ] || break; sleep 0.1; done
check "stopped during a backup"               test -n "$B" -a ! -e "$PIDF"
check "  ...reported as 'interrupted'"       logged 'backup in progress interrupted'
check "  ...not finished"                     not logged 'file\(s\) copied'
check "  ...only a .partial folder left"     sh -c 'ls -d /root/backup/*.partial'
rm -f "$DOCS/disk.img"
stop_all

$T/make_data.sh >/dev/null
echo
echo "$pass passed, $fail failed."
exit "$fail"
