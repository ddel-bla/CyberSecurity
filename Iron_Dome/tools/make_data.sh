#!/bin/sh
# Recreate /home/user/documents: ordinary files (text, CSV, code...) whose
# entropy is low, plus some compressed ones whose entropy is high by nature.
set -eu

DIR=/home/user/documents
rm -rf "$DIR"
mkdir -p "$DIR/projects/old" "$DIR/archive"

text() {   # text FILE LINES: readable text, about 4-5 bits/byte
    i=0
    while [ "$i" -lt "$2" ]; do
        echo "Line $i of $1: the quarterly report shows steady growth in every region."
        i=$((i + 1))
    done > "$1"
}

for n in 1 2 3 4 5 6 7 8 9 10 11 12; do
    text "$DIR/report_$n.txt" 60
done
text "$DIR/budget.csv" 80
text "$DIR/notes.md" 40
text "$DIR/projects/main.c" 50
text "$DIR/projects/old/archive.log" 100
text "$DIR/archive/letter.txt" 40
head -c 20000 /dev/urandom > "$DIR/archive/keys.bin"   # binary data: random-like
head -c 20000 /dev/urandom > "$DIR/photo.jpg"       # compressed format: random-like
head -c 20000 /dev/urandom > "$DIR/backup.zip"
chown -R user:user /home/user
echo "/home/user/documents recreated: $(find "$DIR" -type f | wc -l) files."
