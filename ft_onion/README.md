# ft_onion

Cybersecurity Piscine: a static web page served by Nginx as a Tor hidden
service (`xxxxxxxx.onion`), with HTTP on port 80 and hardened SSH on port 4242.

| File / folder | What it is |
|---|---|
| `index.html` | The static page |
| `nginx.conf` | Nginx configuration (port 80, only on 127.0.0.1) |
| `sshd_config` | OpenSSH configuration (port 4242, only on 127.0.0.1, hardened) |
| `torrc` | Tor configuration: publishes the hidden service |
| `Dockerfile`, `entrypoint.sh` | Image of the service (Nginx + SSH + Tor) |
| `tester/` | Image of the evaluation tool (Tor client, manual, checks) |
| `docker-compose.yml`, `Makefile` | Build and run both images |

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
hidden service can take a few minutes (up to about 4 after a restart) to be
reachable through Tor: the manual says when.

## 3. Open the manual

Open <http://localhost:8080> in a browser. It shows the `.onion` address, how to
open the site, live checks of HTTP and SSH through Tor, the commands to verify
everything by hand and an evaluation checklist.

## Stop

```sh
make down     # stop (the .onion address is kept for the next start)
make clean    # remove containers, images and volumes (new address next time)
```
