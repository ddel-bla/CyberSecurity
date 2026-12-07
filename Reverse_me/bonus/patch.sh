#!/bin/sh
# Patch level1, level2 and level3 so that they accept any password.
#
# Usage: ./patch.sh [binary_dir] [output_dir]
#        defaults: ../binary  ./patched   (relative to this script)
#
# Only standard tools are used (sh, sha256sum, cp, printf, dd, cmp), no
# library is preloaded and nothing is injected at run time: the patched
# files are plain modified copies of the originals.
#
# In these PIE binaries the executable segment is loaded at the same offset
# it has in the file (LOAD 0x1000 -> vaddr 0x1000), so the address that
# objdump shows for an instruction is also its offset in the file.
# See PATCHES.md for the explanation of every byte.

set -eu

HERE=$(cd "$(dirname "$0")" && pwd)
SRC=${1:-$HERE/../binary}
OUT=${2:-$HERE/patched}

# sha256 of the binaries as given on the intra
SUM_level1=f25a360168f7b1fbd88fdb3a606245cb8a60c6fac9707db2c1b87db4827c4e54
SUM_level2=a1282f5a863c6b4bf164d07efe305db5c5e98086563d8ccc58a02c179c9d1d2a
SUM_level3=7d60f0c5bb67650cd409bf33cf840068ae443f8aae5b0ecd1f9d41c19dc8ee3e

# apply_patch FILE OFFSET_HEX "OLD BYTES" "NEW BYTES" DESCRIPTION
apply_patch() {
	file=$1 off=$(( $2 )) old=$3 new=$4 desc=$5
	len=$(echo "$old" | wc -w)
	got=$(od -An -tx1 -v -j "$off" -N "$len" "$file" | tr -s ' \n' ' ' | sed 's/^ //; s/ $//')
	if [ "$got" != "$old" ]; then
		echo "  ERROR at $2: expected [$old], found [$got]" >&2
		exit 1
	fi
	bytes=$(for b in $new; do printf '\\%03o' "0x$b"; done)
	printf "$bytes" | dd of="$file" bs=1 seek="$off" conv=notrunc status=none
	printf '  %-7s %-20s -> %-20s %s\n' "$2" "$old" "$new" "$desc"
}

mkdir -p "$OUT"

for lvl in level1 level2 level3; do
	eval "want=\$SUM_$lvl"
	have=$(sha256sum "$SRC/$lvl" | cut -d' ' -f1)
	if [ "$have" != "$want" ]; then
		echo "$SRC/$lvl is not the original binary (sha256 mismatch)" >&2
		exit 1
	fi
	cp "$SRC/$lvl" "$OUT/$lvl"
	chmod 755 "$OUT/$lvl"
done

echo "level1 (i386)"
apply_patch "$OUT/level1" 0x1244 "0f 85 16 00 00 00" "90 90 90 90 90 90" \
	"jne Nope  -> nop x6 (always Good job)"

echo "level2 (i386)"
apply_patch "$OUT/level2" 0x131e "0f 84 08 00 00 00" "90 e9 08 00 00 00" \
	"je  -> jmp (ignore scanf result)"
apply_patch "$OUT/level2" 0x1337 "0f 84 08 00 00 00" "90 e9 08 00 00 00" \
	"je  -> jmp (ignore input[1] != '0')"
apply_patch "$OUT/level2" 0x1350 "0f 84 08 00 00 00" "90 e9 08 00 00 00" \
	"je  -> jmp (ignore input[0] != '0')"
apply_patch "$OUT/level2" 0x146d "0f 85 0d 00 00 00" "90 90 90 90 90 90" \
	"jne no()  -> nop x6 (always ok())"

echo "level3 (x86-64)"
apply_patch "$OUT/level3" 0x135a "0f 84 05 00 00 00" "90 e9 05 00 00 00" \
	"je  -> jmp (ignore scanf result)"
apply_patch "$OUT/level3" 0x1370 "0f 84 05 00 00 00" "90 e9 05 00 00 00" \
	"je  -> jmp (ignore input[1] != '2')"
apply_patch "$OUT/level3" 0x1386 "0f 84 05 00 00 00" "90 e9 05 00 00 00" \
	"je  -> jmp (ignore input[0] != '4')"
apply_patch "$OUT/level3" 0x1483 "83 e8 fe 0f 84 aa 00 00 00" "e9 d6 00 00 00 90 90 90 90" \
	"switch    -> jmp 0x155e (case 0: Good job)"

echo
echo "Patched binaries written to $OUT"
for lvl in level1 level2 level3; do
	echo "  $lvl: $(cmp -l "$SRC/$lvl" "$OUT/$lvl" | wc -l) bytes changed"
done
