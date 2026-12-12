#!/bin/bash
# Automatic checks of stockholm, run inside the container (make test).
# Each check prints PASS or FAIL; the exit code is the number of failures.
set -u

KEY="evaluation-key-0123456789"
INF="$HOME/infection"
pass=0; fail=0

check() {   # check "description" command...
    if "${@:2}" >/dev/null 2>&1; then
        echo "  PASS  $1"; pass=$((pass + 1))
    else
        echo "  FAIL  $1"; fail=$((fail + 1))
    fi
}
reset()      { /opt/stockholm/make_infection.sh >/dev/null; rm -f "$HOME/stockholm.key"; }
sums()       { (cd "$INF" && find . -type f ! -name '*.ft' -exec sha256sum {} + | sort); }
targets()    { (cd "$INF" && find . -type f | grep -icE '\.(txt|csv|sh|c|sql|key|jpg|png|pdf|docx|xlsx|pptx|mp3|mp4|zip|tar|sqlite3|doc|iso)$'); }
count_ft()   { find "$INF" -type f -name '*.ft' ! -name already.ft | wc -l; }

echo "== options"
check "-h shows the help"                   sh -c 'stockholm -h | grep -q -- --reverse'
check "--help shows the help"               sh -c 'stockholm --help | grep -q -- --silent'
check "-v shows the version"                sh -c 'stockholm -v | grep -q "stockholm 1.0"'
check "--version shows the version"         sh -c 'stockholm --version | grep -q "stockholm 1.0"'
check "-r without a key is an error"        sh -c '! stockholm -r'
check "-r and -k together is an error"      sh -c "! stockholm -r $KEY -k $KEY"
check "unknown option is an error"          sh -c '! stockholm --nope'

echo "== encryption"
reset
before=$(sums); expected=$(targets)
check "key of 15 characters is refused"     sh -c '! stockholm -k 123456789012345'
check "  ...and nothing was encrypted"      test "$(count_ft)" -eq 0
stockholm -k "$KEY" > /tmp/out.txt 2>&1; rc=$?
check "encryption exits with 0"             test "$rc" -eq 0
check "every encrypted file is shown"       test "$(grep -c '^encrypted' /tmp/out.txt)" -eq "$expected"
check "all $expected targeted files now end in .ft" test "$(count_ft)" -eq "$expected"
check "no targeted file left in clear"      test "$(targets)" -eq 0
check "subfolders are included"             test -f "$INF/work/old/data.csv.ft"
check "hidden files are included"           test -f "$INF/.hidden.txt.ft"
check "upper-case extensions are included"  test -f "$INF/BACKUP.ZIP.ft"
check "other extensions are left alone"     sh -c "cd $INF && test -f README.md -a -f config.ini -a -f Makefile -a -f image.webp"
check "a file already in .ft is not renamed" sh -c "test -f $INF/already.ft -a ! -e $INF/already.ft.ft"
check "symbolic links are not followed"     sh -c "test -L $INF/passwd_link.txt -a ! -e $INF/passwd_link.txt.ft && grep -q '^root:' /etc/passwd"
check "the content is really encrypted"     sh -c "! grep -rq 'Meeting at 10:00' $INF"
check "the file starts with the header"     sh -c "head -c 7 $INF/notes.txt.ft | grep -q STKHLM1"
stockholm -k "$KEY" > /tmp/out2.txt 2>&1
check "a second run encrypts nothing new"   sh -c "grep -q '^0 file(s) encrypted' /tmp/out2.txt"
check "  ...and never adds .ft twice"       sh -c "! find $INF -name '*.ft.ft' | grep -q ."

echo "== reverse"
stockholm -r "wrong-key-but-long-enough" > /tmp/out3.txt 2>&1; rc=$?
check "a wrong key fails"                   test "$rc" -ne 0
check "  ...says why"                       grep -q 'wrong key' /tmp/out3.txt
check "  ...and keeps the files encrypted"  test "$(count_ft)" -eq "$expected"
check "a short key is refused with -r"      sh -c '! stockholm -r short'
stockholm -r "$KEY" > /tmp/out4.txt 2>&1; rc=$?
check "a correct restore exits with 0"      test "$rc" -eq 0
check "  ...and reports no error"           grep -q "^$expected file(s) restored, 1 skipped, 0 error(s)" /tmp/out4.txt
check "every restored file is shown"        test "$(grep -c '^restored' /tmp/out4.txt)" -eq "$expected"
check "no .ft file left (except already.ft)" test "$(count_ft)" -eq 0
check "already.ft is skipped, not touched"  sh -c "grep -q '^skipped .*already.ft: not a file encrypted by stockholm' /tmp/out4.txt && test -f $INF/already.ft"
check "every file is identical to the original" test "$(sums)" = "$before"

echo "== damaged files (they have the header: still errors)"
reset
stockholm -s -k "$KEY"
printf 'STKHLM1' > "$INF/notes.txt.ft"                     # header only: cut short
python3 -c 'import sys; f = open(sys.argv[1], "r+b"); f.seek(100); b = f.read(1); f.seek(100); f.write(bytes([b[0] ^ 1]))' "$INF/work/disk.iso.ft"   # one bit flipped
stockholm -r "$KEY" > /tmp/out10.txt 2>&1; rc=$?
check "a damaged file makes the exit code 1" test "$rc" -eq 1
check "  ...truncated file: reported"       grep -q 'notes.txt.ft: truncated file' /tmp/out10.txt
check "  ...modified file: reported"        grep -q 'disk.iso.ft: wrong key, or the file was modified' /tmp/out10.txt
check "  ...both kept, the rest restored"   sh -c "test -f $INF/notes.txt.ft -a -f $INF/work/disk.iso.ft && grep -q '^$((expected - 2)) file(s) restored, 1 skipped, 2 error(s)' /tmp/out10.txt"

echo "== silent mode"
reset
out=$(stockholm -s -k "$KEY" 2>&1)
check "-s: encryption prints nothing"       test -z "$out"
check "-s: files encrypted anyway"          test "$(count_ft)" -eq "$expected"
out=$(stockholm --silent -r "wrong-key-but-long-enough" 2>&1)
check "-s: even errors print nothing"       test -z "$out"
out=$(stockholm --silent -r "$KEY" 2>&1)
check "-s: reverse prints nothing"          test -z "$out"
check "-s: files restored"                  test "$(count_ft)" -eq 0

echo "== output closed early (stockholm | head -1)"
reset
stockholm -k "$KEY" 2>&1 | head -1 > /dev/null; rc=${PIPESTATUS[0]}
check "exit code 0"                         test "$rc" -eq 0
check "  ...and all the files encrypted"    test "$(count_ft)" -eq "$expected"
stockholm -s -r "$KEY"

echo "== key created by the program"
reset
before=$(sums)
stockholm > /tmp/out5.txt 2>&1
check "a 32-character key is created"       sh -c "test \$(tr -d '\n' < $HOME/stockholm.key | wc -c) -eq 32"
check "  ...readable only by the user"      test "$(stat -c %a "$HOME/stockholm.key")" = 600
check "  ...and shown once"                 grep -q 'New key' /tmp/out5.txt
stockholm -r "$(cat "$HOME/stockholm.key")" > /tmp/out9.txt 2>&1
check "restore with the created key"        grep -q "^$expected file(s) restored" /tmp/out9.txt
check "  ...files identical"                test "$(sums)" = "$before"

echo "== errors never stop the program"
reset
chmod 000 "$INF/notes.txt"
stockholm -k "$KEY" > /tmp/out6.txt 2>&1; rc=$?
check "unreadable file: reported"           grep -q 'notes.txt: Permission denied' /tmp/out6.txt
check "  ...the others are still encrypted" test "$(count_ft)" -eq $((expected - 1))
check "  ...exit code 1, no traceback"      sh -c "test $rc -eq 1 && ! grep -q Traceback /tmp/out6.txt"
chmod 600 "$INF/notes.txt"; stockholm -s -r "$KEY"
mkdir -p /tmp/emptyhome
HOME=/tmp/emptyhome stockholm -k "$KEY" > /tmp/out7.txt 2>&1; rc=$?
check "no ~/infection: clear error, exit 1" sh -c "test $rc -eq 1 && grep -q 'not found' /tmp/out7.txt && ! grep -q Traceback /tmp/out7.txt"
HOME=/tmp/emptyhome stockholm > /dev/null 2>&1
check "  ...and no key file is created"     test ! -e /tmp/emptyhome/stockholm.key
rm -rf /tmp/linkhome; mkdir -p /tmp/linkhome; ln -s /etc /tmp/linkhome/infection
HOME=/tmp/linkhome stockholm -k "$KEY" > /tmp/out8.txt 2>&1; rc=$?
check "~/infection as a link: refused"      sh -c "test $rc -eq 1 && grep -q 'symbolic link' /tmp/out8.txt"

reset
echo
echo "$pass passed, $fail failed. (~/infection has been recreated)"
exit "$fail"
