#!/bin/sh
# Recreate ~/infection with sample files to test stockholm.
#   - files with WannaCry extensions (must be encrypted), also in subfolders,
#     hidden, in upper case and one bigger file
#   - files with other extensions (must be left alone)
#   - symbolic links pointing outside the folder (must never be followed)
set -eu

DIR="$HOME/infection"
[ -d "$DIR" ] && chmod -R u+rwX "$DIR"
rm -rf "$DIR"
mkdir -p "$DIR/work/old"
cd "$DIR"

# --- targeted by WannaCry -----------------------------------------------------
printf 'Meeting at 10:00. Bring the budget.\n'          > notes.txt
printf 'name,amount\nrent,950\nfood,300\n'              > budget.csv
printf '#!/bin/sh\necho hello\n'                        > script.sh
printf '#include <stdio.h>\nint main(void){return 0;}\n' > main.c
printf 'SELECT * FROM users;\n'                         > query.sql
printf -- '-----BEGIN PRIVATE KEY-----\nMIIfake\n-----END PRIVATE KEY-----\n' > server.key
printf 'secret diary\n'                                 > .hidden.txt
for f in photo.jpg logo.png report.pdf letter.docx sheet.xlsx slides.pptx \
         song.mp3 video.mp4 archive.zip backup.tar database.sqlite3 BACKUP.ZIP; do
    head -c 2048 /dev/urandom > "$f"
done
printf 'Quarterly report, confidential.\n'              > work/report.doc
printf 'id;value\n1;42\n'                               > work/old/data.csv
head -c 3145728 /dev/urandom > work/disk.iso            # 3 MiB

# --- not targeted: must stay as they are --------------------------------------
printf '# Readme\n'                                     > README.md
printf '[main]\nkey=value\n'                            > config.ini
printf 'no extension\n'                                 > Makefile
head -c 1024 /dev/urandom > image.webp
printf 'already has the extension\n'                    > already.ft

# --- symbolic links to the outside: must never be followed --------------------
ln -s /etc/passwd   passwd_link.txt
ln -s /etc          etc_link

echo "~/infection recreated: $(find . -type f | wc -l) files, $(find . -type l | wc -l) symbolic links."
