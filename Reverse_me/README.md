# Reverse me

Cybersecurity Piscine: reverse three crackmes, recover a password for each,
re-implement them in C, and (bonus) patch them to accept any password.

| Role | File / folder | What it is |
|---|---|---|
| Mandatory | `level1/ level2/ level3/` | `password` + `source.c` for each binary |
| Mandatory | `binary/` | the three original binaries, as given on the intra |
| Bonus | `bonus/patch.sh` | patches copies of the binaries so they accept any key |
| Bonus | `bonus/PATCHES.md` | every patched byte explained |
| Environment | `Dockerfile`, `docker-compose.yml`, `Makefile` | the evaluation environment |
| Tester | `tester/` | the web manual and its server; `tester/bin/` the check tools (`rev-compare`, `rev-wrong`, `rev-anykey`) and the key lists they share; `tester/fake/` fake re-implementations the notes use to show `rev-compare` catches them |

## Why Docker

- **Nothing to install on the evaluation machine.** The binaries are Linux
  ELF (32- and 64-bit); the image carries `gdb`, `binutils`, `gcc-multilib`
  and the rest, so they run and build without touching the host.
- **One click to check everything.** The manual runs the real binaries, builds
  each `source.c` and compares it against the original (output and exit code,
  on inputs that only the real algorithm handles right), and applies the bonus
  patches. Every button shows the exact command it runs, and each test is paired
  with its counter-check: the keys that must *not* work are really refused
  (by the binary, by `source.c`, and by the original before patching).
- **Reproducible and isolated.** `make clean && make up` rebuilds from scratch;
  the only host port used is `127.0.0.1:8000`.

## 1. Requirements

- Docker with the `docker compose` plugin
- Port 8000 free on `127.0.0.1`

## 2. Start

```sh
make up
```

Without `make`: `docker compose up -d --build`. The first build downloads
Debian packages and takes a couple of minutes.

## 3. Open the manual

Open <http://localhost:8000>. It lets you try passwords, run the checks,
read the disassembly and verify the bonus patches.

## 4. By hand (optional)

```sh
make shell                              # a shell inside the container
cat level1/password | ./binary/level1   # try the submitted password
rev-compare level2                      # source.c vs the original, input by input
make patch                              # write bonus/patched/* inside the container
rev-anykey bonus/patched/level2         # the patched binary accepts any key
```

## Stop

```sh
make down      # stop
make clean     # remove the container and image
```
