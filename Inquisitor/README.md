# Inquisitor

Cybersecurity Piscine: `inquisitor`, an **ARP poisoning** tool. It puts the
attacker between two hosts of a LAN (full duplex), so every packet between them
flows through it, and prints in real time the **names of the files exchanged
over FTP**. On Ctrl+C it restores the real ARP tables.

Only the Python standard library is used: raw `AF_PACKET` sockets, no scapy or
libpcap.

| File / folder | What it is |
|---|---|
| `inquisitor` | The program (Python 3, standard library only) |
| `docker-compose.yml`, `Dockerfile`, `Makefile` | The test LAN: server, victim, attacker |
| `server/` | The FTP server image (vsftpd) |
| `tools/test.sh` | The test suite (drives the three containers) |
| `tools/ftp_session.py` | A sample FTP client run on the victim |

## 1. The lab

```sh
make            # build the images and start the three containers
make test       # run the test suite
make attack     # run the attack by hand (Ctrl+C to stop and restore)
make victim     # one FTP session from the victim (download + upload)
make shell      # root shell in the attacker container
make down       # stop everything
```

Three containers on one bridge network (same Ethernet segment):

| Host | IP | Role |
|---|---|---|
| `server` | 10.42.0.10 | FTP server (the **source**) |
| `victim` | 10.42.0.20 | FTP client (the **target**) |
| `attacker` | 10.42.0.30 | runs `inquisitor` |

Only the attacker gets `NET_RAW` and `NET_ADMIN`. No ports are published.

## 2. Use

```sh
inquisitor <IP-src> <MAC-src> <IP-target> <MAC-target>
inquisitor -v ...          # bonus: print every FTP line, including the login
inquisitor -i eth0 ...     # force the interface (default: autodetect)
```

Example (the MACs are the ones `make attack` fills in):

```sh
inquisitor 10.42.0.10 02:42:0a:2a:00:10 10.42.0.20 02:42:0a:2a:00:20
```

It only accepts **IPv4**, validates every argument, needs **root** (raw
sockets), and never stops on a bad packet. Ctrl+C restores the tables.

## 3. What it does

- **ARP poisoning, full duplex.** It tells the target that `IP-src` is at the
  attacker's MAC, and tells the source that `IP-target` is at the attacker's
  MAC. Both caches now point at the attacker, so it sees both directions. The
  poisoned replies are resent every 2 s.
- **Transparent MITM.** It needs `ip_forward` on and ICMP redirects off, so
  the victims keep their connectivity (otherwise the attack is just a denial
  of service) and are not told to bypass the attacker. It sets them when it
  can and restores them on exit; inside a container `/proc/sys` is read-only,
  so `docker-compose.yml` sets them for the attacker, and inquisitor warns if
  a value in effect is still wrong.
- **FTP sniffing.** It reassembles the FTP control channel (TCP port 21,
  plaintext) and prints the file names: `RETR` (download), `STOR` (upload),
  `DELE`, `RNFR`/`RNTO`, `MKD`, `CWD`... With `-v`, every line is printed,
  requests and replies, including `USER`/`PASS`.
- **Restore.** On Ctrl+C it sends the true mappings back to both hosts so they
  talk directly again. The real MACs go inside the ARP message only: as the
  Ethernet source they would make the switch send the victims' traffic to the
  attacker's port.
- **Prior traffic.** Linux only updates ARP entries that already exist, so
  `make attack` first pings victim -> server; the test suite does the same.

Example output:

```
[ftp] download: report.txt
[ftp] upload: loot.txt
```

> ARP spoofing only works on the local segment and can be used legitimately
> (captive portals). Here it is a lab against machines that are mine.
