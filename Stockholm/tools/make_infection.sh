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

# --- targeted by WannaCry (22 file extensions) --------------------------------
# Selected to cover documents, spreadsheets, code, databases, keys, archives, images,
# audio/video, and compressed files — all in the 178 extensions found in WannaCry.
printf 'Meeting at 10:00. Bring the budget.\n'          > notes.txt           # .txt (documents)
printf 'name,amount\nrent,950\nfood,300\n'              > budget.csv          # .csv (data)
printf '#!/bin/sh\necho hello\n'                        > script.sh           # .sh (code)
printf '#include <stdio.h>\nint main(void){return 0;}\n' > main.c              # .c (code)
printf 'SELECT * FROM users;\n'                         > query.sql           # .sql (databases)
printf -- '-----BEGIN PRIVATE KEY-----\nMIIfake\n-----END PRIVATE KEY-----\n' > server.key # .key (secrets)
printf 'secret diary\n'                                 > .hidden.txt         # (hidden file)
for f in photo.jpg logo.png report.pdf letter.docx sheet.xlsx slides.pptx \
         song.mp3 video.mp4 archive.zip backup.tar database.sqlite3 BACKUP.ZIP; do
    head -c 2048 /dev/urandom > "$f"                    # .jpg/.png/.pdf/.docx/.xlsx/.pptx (documents, images)
done                                                    # .mp3/.mp4 (media), .zip/.tar/.sqlite3 (archives, DBs)
printf 'Quarterly report, confidential.\n'              > work/report.doc     # .doc (also in subfolder)
printf 'id;value\n1;42\n'                               > work/old/data.csv   # (also in nested folder)
head -c 3145728 /dev/urandom > work/disk.iso            # 3 MiB, .iso (also tests large files)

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
