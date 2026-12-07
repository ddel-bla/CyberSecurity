# 42 Cybersecurity Piscine

My solutions to the **42 Cybersecurity Piscine** — a set of projects covering
web scraping, cryptography, reverse engineering, malware behaviour, network
attacks and web exploitation.

Everything runs on **Linux**. The network, malware and exploitation projects are
packaged with **Docker / Docker Compose** so they build and run in isolated,
self-contained labs — nothing touches the host, and no external target is ever
attacked.

> ⚠️ **For learning and authorized testing only.** The offensive tools here
> (ransomware, ARP poisoning, SQL injection) are meant to be run **only** inside
> the lab each project ships, against targets you own. Do not use them anywhere
> you are not explicitly authorized to.

## Projects

Beyond "making it work", each row answers *what the technique is for and where
it is actually used*. Every project links to its own `README.md` (build & run)
and a `notes/` folder that explains it line by line (in Spanish).

| Project | What it does | Key skills | Where it's used in the real world |
|---|---|---|---|
| [Arachnida](Arachnida/) | Image **web scraper** (`spider`) + EXIF **metadata** reader/stripper (`scorpion`) | Scraping, EXIF/metadata | **OSINT & recon** (mapping a target's public assets) and **metadata hygiene** — stripping EXIF/GPS before publishing files; a single photo's metadata has deanonymized people |
| [ft_otp](ft_otp/) | **TOTP** one-time passwords (RFC 6238 over HOTP) | HOTP/TOTP, HMAC, key storage | The **2FA / MFA** behind Google Authenticator & Authy — protects logins (VPN, SSH, banking) when a password is stolen |
| [ft_onion](ft_onion/) | A web page served by **Nginx as a Tor hidden service**, with hardened SSH | Tor hidden services, SSH hardening | **Anonymous, censorship-resistant services** (the SecureDrop model) and **SSH hardening** for any production server |
| [Reverse me](Reverse_me/) | **Reverse engineer** three crackmes, recover each password, re-implement in C | Reverse engineering, x86 asm, GDB | **Malware analysis**, vulnerability research and CTFs — reading software with no source; why client-side "security by obscurity" fails |
| [Stockholm](Stockholm/) | A harmless, lab-only **ransomware** (WannaCry-style extensions), encrypt + restore | File encryption, reversible crypto | Understanding **how ransomware works** in order to detect and defend against it — you can't defend what you don't understand |
| [Iron Dome](Iron_Dome/) | A **daemon that detects ransomware-like activity** on Linux and alerts | Monitoring (inotify), incremental backups | The **blue-team side**: endpoint detection & response, anti-ransomware monitoring and backups |
| [Inquisitor](Inquisitor/) | **ARP poisoning** (full duplex) + live **FTP** filename/login sniffer | ARP spoofing, raw sockets, MITM | **MITM on a LAN** — proves why unencrypted protocols (FTP, HTTP) are dangerous, and drives the fix: encrypt everything, Dynamic ARP Inspection |
| [Vaccine](Vaccine/) | Detects and exploits **SQL injection** from a URL | SQLi (error/boolean/UNION/time), DB fingerprinting | **Web pentesting / DAST** against SQL injection (OWASP Top 10) — attack it to learn to prevent it with parameterized queries |

> These tools are offensive as well as defensive. The point of learning the
> attack is to be able to **build and defend** against it — and to use it only
> where you are authorized.

## Repository layout

```
<project>/
├── README.md            how to build, run and test it
├── Dockerfile           \
├── docker-compose.yml    > isolated lab (network / malware / web projects)
├── Makefile             /
├── notes/               detailed write-up of how it works
├── tools/ or tester/    test scripts and lab helpers
└── <program>            the deliverable itself
```

The project subject (PDF) lives inside each project folder; the full piscine
subject is [`CyberSecurity.pdf`](CyberSecurity.pdf) at the repo root.

## Running a project

Most projects run with Docker:

```sh
cd <project>
make up         # build the images and start the lab (same as: docker compose up --build)
```

[Arachnida](Arachnida/) and [ft_otp](ft_otp/) have no container: they use a
Python virtual environment instead — see their `README.md`. Most projects also
ship a test script under `tools/` or `tester/`.
