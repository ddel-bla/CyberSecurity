#!/bin/bash
# Guided tour of stockholm for the evaluation (make demo), run inside the
# container. Each step says which part of the subject it shows, prints the
# exact command, waits for Enter, runs it and says what to look at.
#   demo.sh        step by step (Enter: run, s: skip, q: quit)
#   demo.sh -y     everything in a row, without pauses
set -u

KEY="evaluation-key-0123456789"
WRONG="this-is-not-the-key-123"
AUTO=0; [ "${1:-}" = "-y" ] && AUTO=1
step=0; total=13

if [ -t 1 ]; then B=$'\e[1m'; C=$'\e[36m'; G=$'\e[32m'; D=$'\e[2m'; N=$'\e[0m'
else B=; C=; G=; D=; N=; fi

cd "$HOME" || exit 1

title() {   # title "what is shown" "requirement of the subject"
    step=$((step + 1))
    printf '\n%s== [%d/%d] %s%s\n' "$B" "$step" "$total" "$1" "$N"
    printf '%sSubject: %s%s\n' "$D" "$2" "$N"
}

run() {     # run "command line": show it, wait, run it in this shell
    printf '\n  %s$ %s%s\n' "$C" "$1" "$N"
    if [ "$AUTO" -eq 0 ]; then
        read -r -p "  [Enter] run  [s] skip  [q] quit " ans < /dev/tty
        case "$ans" in
            q|Q) finish ;;
            s|S) return ;;
        esac
    fi
    eval "$1"
}

look() {    # what the evaluator should check in the output
    printf '%s  -> %s%s\n' "$G" "$1" "$N"
}

finish() {
    if find "$HOME/infection" -name '*.ft' ! -name already.ft 2>/dev/null | grep -q .; then
        printf '\nSome files are still encrypted. Restore them with:\n'
        printf '  stockholm -r %s     (or: /opt/stockholm/make_infection.sh)\n' "$KEY"
    fi
    exit 0
}

snapshot() { (cd "$HOME/infection" && find . -type f -exec sha256sum {} + | sort -k2); }

# ----------------------------------------------------------------------------
cat <<EOF
${B}stockholm - guided tour for the evaluation${N}

Commands you will use (here, inside the container):
  stockholm -h | --help           help
  stockholm -v | --version        version
  stockholm -k KEY                encrypt ~/infection (KEY: 16+ characters)
  stockholm                       encrypt with ~/stockholm.key (created if missing)
  stockholm -r KEY                restore the files
  stockholm -s ...                silent: no output at all (check with: echo \$?)
  ls -lA infection; find infection    see the files
  /opt/stockholm/make_infection.sh    recreate ~/infection from scratch

From the host (Stockholm/): make test (55 automatic checks), make infection,
make show, docker inspect stockholm.

The tour starts from a fresh ~/infection and uses the key: $KEY
EOF
/opt/stockholm/make_infection.sh
rm -f "$HOME/stockholm.key"

# ----------------------------------------------------------------------------
title "Where it runs" \
      "work in a virtual machine or in docker; only in ~/infection"
run 'id; echo "HOME=$HOME"; ls /sys/class/net'
look "normal user (not root), and only the 'lo' interface: no network."
look "from the host, 'docker inspect stockholm' shows no volumes: the host is out of reach."

title "Help and version" \
      "--help / -h shows the help; --version / -v shows the version"
run 'stockholm --help'
run 'stockholm -v'

title "The files before" \
      "only act on files with extensions affected by WannaCry"
run 'ls -lA infection infection/work infection/work/old'
look "WannaCry extensions (.txt .jpg .zip .sql .iso, also BACKUP.ZIP and .hidden.txt),"
look "others (README.md config.ini Makefile image.webp), already.ft, and two links to /etc."
snapshot > /tmp/before.sha256
run 'python3 -c '\''import runpy; print(len(runpy.run_path("/usr/local/bin/stockholm")["WANNACRY_EXTENSIONS"]))'\'''
look "178 extensions, the list found in the WannaCry binary."

title "A short key is refused" \
      "the key will be at least 16 characters long"
run 'stockholm -k 123456789012345; echo "exit $?"'
look "15 characters: refused, exit 1, nothing encrypted."

title "Encrypt" \
      "encrypt the contents, show each encrypted file, add .ft"
run "stockholm -k $KEY; echo \"exit \$?\""
look "each file is listed; subfolders, the hidden file and BACKUP.ZIP included."

title "What was NOT touched" \
      "only WannaCry extensions; if they already end in .ft, they are not renamed"
run 'find infection ! -name "*.ft" ! -type d | sort; ls -l infection/passwd_link.txt infection/etc_link'
look "other extensions in clear, already.ft not renamed (no already.ft.ft),"
look "and the links to /etc/passwd and /etc not followed."

title "Is it really encrypted?" \
      "files encrypted with a known algorithm considered secure (AES-256-GCM)"
run 'grep -r "Meeting" infection; echo "grep exit $?"; file infection/notes.txt.ft; xxd infection/notes.txt.ft'
look "the text is gone; the file starts with STKHLM1, then salt, nonce, ciphertext, tag."
run 'stat -c "%s %n" infection/notes.txt.ft infection/work/disk.iso.ft'
look "each file grows exactly 51 bytes: header 7 + salt 16 + nonce 12 + tag 16."

title "Run it again" \
      "a file already in .ft is not renamed"
run "stockholm -k $KEY; find infection -name '*.ft.ft'"
look "0 files encrypted, and no .ft.ft anywhere."

title "Reverse with a wrong key" \
      "reverse the infection with the key (and never lose a file)"
run "stockholm -r $WRONG; echo \"exit \$?\""
run "find infection -name '*.ft' | wc -l"
look "every file says 'wrong key', exit 1, and the 22 files + already.ft are still there."

title "Reverse with the right key" \
      "restore the files to their original state"
run "stockholm -r $KEY; echo \"exit \$?\""
run 'snapshot | diff /tmp/before.sha256 - && echo "identical to the original"'
look "22 restored, already.ft skipped (it is not ours), exit 0, and byte for byte identical."

title "Silent mode" \
      "with --silent / -s the program will not produce any output"
run "stockholm -s -k $KEY; echo \"exit \$?\""
run "stockholm --silent -r $WRONG; echo \"exit \$?\""
run "stockholm -s -r $KEY; echo \"exit \$?\""
look "no output at all, not even errors: only the exit code (0, 1, 0)."

title "Errors never stop it" \
      "handle errors and never stop unexpectedly"
run "chmod 000 infection/notes.txt; stockholm -k $KEY; echo \"exit \$?\""
look "notes.txt: Permission denied, the other 21 encrypted anyway, exit 1, no traceback."
run "chmod 644 infection/notes.txt; stockholm -s -r $KEY"
run 'mkdir -p /tmp/h; HOME=/tmp/h stockholm; echo "exit $?"; ls -A /tmp/h; rm -rf /tmp/h'
look "no ~/infection: a clear error, and no key file left behind."
run 'mkdir -p /tmp/h; ln -s /etc /tmp/h/infection; HOME=/tmp/h stockholm -k '"$KEY"'; echo "exit $?"; rm -rf /tmp/h'
look "~/infection as a link to /etc: refused."

title "Without -k: a key is created" \
      "encrypt using a key (16+ characters)"
run 'stockholm | grep -v "^encrypted"; ls -l stockholm.key'
look "a random 32-character key, saved in ~/stockholm.key, readable only by the user (600)."
run 'stockholm -s -r "$(cat stockholm.key)"; echo "exit $?"; rm stockholm.key'

# ----------------------------------------------------------------------------
/opt/stockholm/make_infection.sh
cat <<EOF

${B}End of the tour.${N} ~/infection is as it was at the start.
Try anything else the evaluator asks with the commands at the top,
or run 'make test' on the host for the 55 automatic checks.
EOF
