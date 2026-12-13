# ft_onion

Cybersecurity Piscine: a static web page served by Nginx as a Tor hidden
service (`xxxxxxxx.onion`), with HTTP on port 80 and hardened SSH on port 4242.

| File / folder | Role | What it is |
|---|---|---|
| `index.html` | **Mandatory** | The static page served over the `.onion` |
| `nginx.conf` | **Mandatory** | Nginx: HTTP on port 80, only on `127.0.0.1` |
| `sshd_config` | **Mandatory** | OpenSSH: port 4242, only on `127.0.0.1`, hardened (bonus) |
| `torrc` | **Mandatory** | Tor: publishes the hidden service |
| `Dockerfile`, `entrypoint.sh` | Service | Builds and runs the service container (Nginx + SSH + Tor) |
| `docker-compose.yml`, `Makefile` | Orchestration | Build and run both containers |
| `tester/` | Tester | Tor client, gateway, manual and live checks (replaces Tor Browser) |

## Why Docker

- **Nothing to install on the evaluation machine.** Docker is the only
  requirement: Nginx, Tor, OpenSSH, and even the Tor client used to test the
  service, are inside the images.
- **Reproducible.** The same files give the same result on any machine;
  `make clean` + `make up` starts from scratch in a couple of minutes.
- **Isolated.** The service does not touch the host: no package, no system
  configuration, no firewall rule, no published port.
- **Two images.** `ft_onion` is the project itself. `ft_onion_tester` replaces
  Tor Browser: it is a Tor client with a manual, live checks, and a gateway to
  open the `.onion` site in any browser. The two containers are on separate
  networks, so the only path between them is the Tor network.

## 1. Requirements

- Docker with the `docker compose` plugin
- Internet access (Tor has to reach the Tor network)
- Ports 8080, 8081 and 9050 free on `127.0.0.1` (used by the tester only)

## 2. Start

```sh
make up
```

Without `make`: `docker compose up -d --build`.

The first build downloads Debian packages and takes a few minutes. Then the
hidden service can take from seconds to about 6 minutes after a restart to be
reachable through Tor: the manual says when.

## 3. Open the manual

Open <http://localhost:8080> in a browser. It shows the `.onion` address, how to
open the site, tests grouped by topic (HTTP, SSH, no open ports) and an
evaluation checklist. Each test says what to watch in
`docker logs -f --tail 0 ft_onion`, and runs either with a button or with the
same command in a terminal.

## Stop

```sh
make down     # stop (the .onion address is kept for the next start)
make clean    # remove containers, images and volumes (new address next time)
```
