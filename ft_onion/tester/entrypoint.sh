#!/bin/bash
# ft_onion tester - start-up
#   1. Tor client (SOCKS proxy on port 9050)
#   2. gateway on port 8081: http://localhost:8081 -> Tor -> the .onion site
#   3. manual and live checks on port 8080
set -euo pipefail

mkdir -p /var/log/tor
chown debian-tor:debian-tor /var/log/tor
tor -f /etc/tor/torrc &

# The gateway needs the .onion address, published by the ft_onion container
(
    until [ -s /shared/hostname ]; do sleep 1; done
    HOST=$(cat /shared/hostname)
    echo "tester: gateway ready, http://localhost:8081 -> http://$HOST/ (through Tor)"
    # server.py checks in the background when the hidden service becomes
    # reachable (the manual shows it in its status panel).
    # SOCKS4A: the name is sent to Tor, which is the only one able to resolve .onion
    exec socat TCP-LISTEN:8081,fork,reuseaddr SOCKS4A:127.0.0.1:"$HOST":80,socksport=9050
) &

echo "tester: manual on http://localhost:8080"
exec python3 /opt/tester/server.py
