# Bonus — patching the binaries

Goal: each binary must print `Good job.` for **any** password.
`patch.sh` makes a copy of each original and overwrites a few bytes in it.
Nothing is injected at run time and no library is preloaded (`LD_PRELOAD` is
forbidden by the subject): the patched file is a plain modified ELF.

## How the offsets were found

All three are **PIE** binaries whose executable segment is mapped at the same
place it sits in the file:

```
LOAD  off 0x1000  vaddr 0x1000  R E
```

So the virtual address `objdump` prints for an instruction is also its **file
offset**. `patch.sh` checks the original bytes at each offset (and the sha256
of the whole file) before writing, so it refuses to touch anything but the
exact binaries from the intra.

The two 32-bit conditional jumps use the opcodes:

- `0F 84 rel32` = `je`  (jump if equal / ZF=1)
- `0F 85 rel32` = `jne` (jump if not equal)

Both are 6 bytes. We rewrite them in place, keeping the length, two ways:

- **To never jump** (fall through to the success branch): replace the 6 bytes
  with six `nop` (`90`).
- **To always jump** (skip a check that would call the failure function):
  turn it into an unconditional `jmp rel32` of the same length —
  `90 E9 rel32` (one `nop` + `E9` + the original 4-byte displacement). The
  displacement is unchanged because `je`/`jmp` measure it from the same point
  (the end of the instruction).

## level1 (i386)

One comparison, `strcmp` result in `eax`, then `jne` to `Nope.`.

| Offset | Original | Patched | Effect |
|---|---|---|---|
| `0x1244` | `0F 85 16 00 00 00` (`jne`) | `90 90 90 90 90 90` | never jumps to `Nope.`, always reaches `Good job.` |

6 bytes changed.

## level2 (i386)

Three guards call `no()` (which `exit(1)`s) and one final `jne` calls `no()`.
The three guards are structured as `je <continue>; call no`, so to defeat them
we make the `je` an unconditional `jmp` (skip the `call no`). The final test is
`jne no`, defeated with `nop`s like level1.

| Offset | Original | Patched | Effect |
|---|---|---|---|
| `0x131e` | `0F 84 08 …` (`je`)  | `90 E9 08 00 00 00` | ignore `scanf() != 1` |
| `0x1337` | `0F 84 08 …` (`je`)  | `90 E9 08 00 00 00` | ignore `input[1] != '0'` |
| `0x1350` | `0F 84 08 …` (`je`)  | `90 E9 08 00 00 00` | ignore `input[0] != '0'` |
| `0x146d` | `0F 85 0D …` (`jne`) | `90 90 90 90 90 90` | always reach `ok()` |

12 bytes changed. The key-building loop still runs on whatever was typed, but
its result is no longer checked.

## level3 (x86-64)

Same three guards (here calling `___syscall_malloc()`, the renamed `Nope.`
function), then instead of a single `jne` the success test is a `switch` on the
`strcmp` result where only `case 0` calls `____syscall_malloc()` (`Good job.`)
at `0x155e`.

The three guards are patched like level2. For the switch we overwrite its first
instruction with a direct `jmp` to the `Good job.` case:

- At `0x1483` the original is `83 E8 FE` (`sub eax,-2`) + `0F 84 AA 00 00 00`
  (`je 0x1536`), 9 bytes.
- Replaced with `E9 D6 00 00 00` (`jmp 0x155e`) + `90 90 90 90` (padding).
- `0x155e - 0x1488 = 0xD6`, measured from the end of the 5-byte `jmp`.

| Offset | Original | Patched | Effect |
|---|---|---|---|
| `0x135a` | `0F 84 05 …` (`je`) | `90 E9 05 00 00 00` | ignore `scanf() != 1` |
| `0x1370` | `0F 84 05 …` (`je`) | `90 E9 05 00 00 00` | ignore `input[1] != '2'` |
| `0x1386` | `0F 84 05 …` (`je`) | `90 E9 05 00 00 00` | ignore `input[0] != '4'` |
| `0x1483` | `83 E8 FE 0F 84 AA 00 00 00` | `E9 D6 00 00 00 90 90 90 90` | jump straight to the `Good job.` case |

15 bytes changed.

## Running it

```sh
./patch.sh                    # reads ../binary, writes ./patched
./patched/level1              # any input -> Good job.
```
