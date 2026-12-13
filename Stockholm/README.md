# Stockholm

Cybersecurity Piscine: a harmless ransomware, **for learning only**. It encrypts
the files of `~/infection` whose extension was targeted by WannaCry, adds `.ft`
to their name, and restores them with the key.

| Role | File / folder | What it is |
|---|---|---|
| Mandatory | `stockholm` | the main program (Python 3) |
| Mandatory | `tools/make_infection.sh` | recreates the test files |
| Mandatory | `tools/test.sh` | 55 automatic checks |
| Docker | `Dockerfile`, `docker-compose.yml`, `Makefile` | the isolated environment |
| Reference | `notes/stockholm.md` | how it works (Spanish) |

## 1. Start (Docker)

The subject requires a VM or Docker: the program only runs inside the
container, as a normal user, with no network and no access to the host.

```sh
make            # build the image and start the container (creates ~/infection)
make shell      # open a shell in the container, then use stockholm there
```

Other targets: `make demo` (guided tour of every requirement), `make help`,
`make infection`, `make show`, `make test` (55 checks), `make down`, `make clean`.

**Note:** `scrypt` (the key derivation) is intentionally slow (~50 ms per file
with `n=2^14, r=8, p=1`). With 10,000 files, encryption takes ~8 minutes.

## 2. Use

```sh
stockholm -k my-key-of-16-chars-min   # encrypt with this key
stockholm                             # encrypt with ~/stockholm.key (created if missing)
stockholm -r my-key-of-16-chars-min   # restore the files
stockholm -s ...                      # silent: no output at all
stockholm -h | -v                     # help | version
```

- Only `~/infection` is touched (subfolders included). Symbolic links are never
  followed; a `~/infection` that is a link is refused.
- Only the 178 extensions found in WannaCry are encrypted (any case).
- Files already ending in `.ft` are not encrypted or renamed again. With `-r`,
  a `.ft` that does not start with the `STKHLM1` header was not created by
  stockholm: it is skipped with a notice, and is not an error.
- The key must be at least 16 characters long. A wrong key is detected: the
  files stay encrypted.
- Any error (unreadable file, wrong key, damaged `.ft`...) is reported and the program goes on
  with the next file. Exit code 0 if everything worked, 1 otherwise.

## 3. Encryption

AES-256-GCM (`cryptography` library). Each file gets its own AES key, derived
from the key with scrypt and a random salt, and a random nonce. The `.ft` file
is `STKHLM1 | salt | nonce | ciphertext | tag`: the tag detects a wrong key or
any modification. Files are written to a temporary file first, so an original is
never lost half-way.
