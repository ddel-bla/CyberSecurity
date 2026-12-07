# Iron Dome

Cybersecurity Piscine (optional): `irondome`, a daemon that detects
ransomware-like activity on Linux and writes its alerts to
`/var/log/irondome/irondome.log`.

| File / folder | What it is |
|---|---|
| `irondome` | The program (Python 3, standard library only) |
| `tools/test.sh` | The test suite: 51 checks of every required property |
| `tools/ransomware.sh`, `tools/disk_reader.py` | Simulators used by the tests |
| `Dockerfile`, `docker-compose.yml`, `Makefile` | The Linux test environment |

## 1. Start

```sh
make            # build the image and start the container
make test       # run the test suite (about 2 minutes)
make start      # start the daemon on /home (default path)
make log        # follow the alerts
make status     # process, memory and limits
make stop       # stop the daemon
make shell      # root shell in the container, to try things by hand
```

The program itself is a plain Linux daemon: in a VM, copy `irondome` and run it
as root. Docker only gives everyone the same system to test it.

## 2. Use

```sh
irondome [PATH ...]                  # watch these files/folders (default: /home)
irondome --backup-interval 3600 ...  # bonus: incremental backup every hour
irondome --stop                      # stop the daemon
irondome -f ...                      # stay in the foreground (debugging)
irondome --read-limit 50 --cpu-limit 50   # thresholds (MB/s, % of a core)
```

Suggested paths when choosing: `/home` (user data, the default), `/root`,
`/srv` and `/var/www` (served data), `/etc` (configuration), databases in
`/var/lib`.

## 3. What it detects

| Alert | How |
|---|---|
| `[disk-read]` | A process reading more than 50 MB/s from disk for 3 s (`/proc/<pid>/io`) |
| `[crypto]` | A process at more than 50% CPU for 3 s that is a crypto tool (`openssl`, `gpg`...) or has a crypto library loaded (`libcrypto`, `libsodium`...) |
| `[entropy]` | A watched file whose content becomes random-like (above 7.5 bits/byte, +1.0 at least), also when it is replaced by an encrypted copy (`a.txt` -> `a.txt.locked`) (inotify) |
| `[ransomware]` | 5 entropy alerts in 10 s |

Requirements: root only, runs as a daemon (double fork, pid file, one instance),
memory capped at 100 MB (`RLIMIT_AS`), every error logged without stopping.
Bonus: `~/backup/<date>/` snapshots where unchanged files are hard links to the
previous snapshot (incremental), the 20 most recent kept, owned by root
(a ransomware running as the user cannot touch them).
