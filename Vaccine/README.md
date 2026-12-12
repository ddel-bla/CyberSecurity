# Vaccine

Cybersecurity Piscine: `vaccine`, a tool that **detects and exploits SQL
injection** from a URL. Given a parameter, it runs a battery of tests, says
whether it is injectable and by which technique, fingerprints the database
engine, and — when vulnerable — extracts the version, databases, tables,
columns and a full dump.

Only the Python standard library is used (`urllib`). **No library that
automates SQL injection** (no sqlmap): every payload is built by hand.

| File / folder | What it is |
|---|---|
| `vaccine` | The tool (Python 3, standard library only) |
| `target/` | A deliberately vulnerable web app (SQLite + MySQL backends) |
| `docker-compose.yml`, `Dockerfile`, `Makefile` | The lab: db, web target, scanner |
| `tools/test.sh` | The test suite |

> ⚠️ Use `vaccine` **only** against targets you are authorised to test. The lab
> here (`target/`) is exactly that: a vulnerable app that is mine to attack.

## 1. The lab

```sh
make            # build and start db (MySQL), web (target), scanner (the tool)
make test       # run the test suite
make scan-sqlite   # scan the SQLite GET endpoint by hand
make scan-mysql    # scan the MySQL GET endpoint
make scan-login    # scan the SQLite POST login endpoint
make shell      # shell in the scanner container
make down       # stop everything
```

The target is a small vulnerable **shop** bundled in this repo (`target/`). Once
`make` is up you can browse it at **http://localhost:8000** and try injections
by hand in the forms (e.g. product id `1 OR 1=1`, or login password
`' OR '1'='1`), just like a real site.

Three containers on a private network:

| Host | Role |
|---|---|
| `db` | MySQL 8, one of the two target engines |
| `web` | the vulnerable web app (`/sqlite/*` and `/mysql/*`) |
| `scanner` | runs `vaccine` against `web` |

## 2. Use

```sh
vaccine [-o FILE] [-X METHOD] [--data "k=v&..."] URL
```

| Option | Meaning |
|---|---|
| `-o FILE` | results storage file (default `vaccine_results.json`, created on first run) |
| `-X METHOD` | `GET` (default) or `POST` |
| `--data "k=v&..."` | parameters to test with `POST` |
| `--cookie`, `--user-agent` | custom request headers (bonus) |
| `-V` | version |

Examples:

```sh
vaccine "http://web:8000/sqlite/product?id=1"
vaccine "http://web:8000/mysql/product?id=1"
vaccine -X POST --data "username=admin&password=x" "http://web:8000/sqlite/login"
vaccine --user-agent "Mozilla/5.0" -o scan.json "http://web:8000/mysql/product?id=1"
```

Exit code: `0` if an injection was found, `2` if none, `1` on an input error
(bad URL, POST without `--data`, and also bad options such as `-X PUT`).

## 3. What it does

- **Parameters.** It takes them from the URL query (GET) or from `--data` (POST)
  and tests each one in turn.
- **Detection techniques (4, ≥2 required):**
  - **error-based** — breaks the query with `'`, `"`, `')`... and recognises the
    DB error message (which also fingerprints the engine);
  - **boolean-based blind** — a true and a false condition must give two
    different pages (after masking digits and whitespace), one of them close to
    the original, and the same two pages again when the pair is re-sent. Exact
    comparison plus the repeat, not a similarity threshold, so it catches a
    small change in a big page (a login's "Logged in" vs "Invalid credentials")
    without flagging pages that change on their own;
  - **UNION-based** — finds the column count (`ORDER BY`) and a reflected column;
  - **time-based blind** — a `SLEEP(5)` payload that makes the server hang.
- **Engines (5 fingerprinted, ≥2 required):** MySQL/MariaDB, SQLite, PostgreSQL,
  MS SQL Server, Oracle.
- **Extraction** (when vulnerable): version, current database, tables, columns
  and a full dump — via UNION (all engines) or error-based `extractvalue`
  (MySQL). The XPATH error only shows 32 characters and the page may escape
  what it shows, so `extractvalue` reads the value as `HEX()` in 24-digit
  `MID()` chunks and decodes it: long values and multi-row dumps come out
  whole.
- **Storage.** Every run is appended to the JSON file (`-o`, or the default),
  with the URL, method, techniques, the exact payload each one sent (for UNION
  the `UNION SELECT` that proved the reflection, with the column count in
  `detail`) and the extracted data.

Example:

```
[*] testing parameter: 'id'
    [+] error-based: id=1'
    [+] boolean-based blind: id=1 AND 1=1-- -
    [+] UNION-based: id=-1 UNION SELECT 'qZx0qZx','qZx1qZx','qZx2qZx','qZx3qZx'-- -  (4 columns, reflected at position 1)
    [+] engine: SQLite
    [+] tables: products, users
    [+] users (id, username, password, email): 3 row(s)
          1 | admin | S3cr3t_P4ss! | admin@shop.local
```

## 4. Notes

The vulnerable target (`target/app.py`) concatenates input straight into its
SQL and echoes database errors on purpose — the "filtering errors in the data
input" the subject asks you to find. Never write code like that for real; the
fix is parameterised queries (prepared statements) and not leaking errors.
