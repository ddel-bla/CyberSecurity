#!/bin/bash
# ft_onion - start-up of the hidden service container.
#   1. prepare the persistent folders and the SSH keys
#   2. start Nginx, SSH and Tor
#   3. share the .onion address with the tester container
# If any of the three programs stops, the container stops.
set -euo pipefail

DATA=/var/lib/ft_onion          # persistent volume: Tor keys + SSH host key
SHARED=/shared                  # volume shared with the tester container
HS_DIR=$DATA/tor/hidden_service

# --- 1. folders and keys ---------------------------------------------------
mkdir -p "$DATA/tor" "$DATA/ssh"
chown -R debian-tor:debian-tor "$DATA/tor"
chmod 700 "$DATA/tor"

# SSH host key (identifies the server), created once and kept in the volume
if [ ! -f "$DATA/ssh/ssh_host_ed25519_key" ]; then
    ssh-keygen -q -t ed25519 -N "" -C "ft_onion host key" -f "$DATA/ssh/ssh_host_ed25519_key"
fi

# Evaluator key pair: the public key is authorized for the user "onion";
# the private key stays in the shared volume for the tester container.
mkdir -p "$SHARED"
if [ ! -f "$SHARED/id_ed25519" ]; then
    ssh-keygen -q -t ed25519 -N "" -C "evaluator" -f "$SHARED/id_ed25519"
fi
install -d -m 700 -o onion -g onion /home/onion/.ssh
install -m 600 -o onion -g onion "$SHARED/id_ed25519.pub" /home/onion/.ssh/authorized_keys
rm -f "$SHARED/hostname"

# --- 2. services --------------------------------------------------------------
nginx -t -q
/usr/sbin/sshd -t
nginx -g 'daemon off;' &
NGINX_PID=$!
/usr/sbin/sshd -D -e &
SSHD_PID=$!
tor -f /etc/tor/torrc &
TOR_PID=$!

# "docker stop" sends SIGTERM to this script (PID 1). As PID 1, bash ignores
# it unless there is a trap, and Docker kills everything 10 s later. Stop the
# three services cleanly instead.
stop() {
    kill -TERM "$NGINX_PID" "$SSHD_PID" "$TOR_PID" 2>/dev/null || true
    wait "$NGINX_PID" "$SSHD_PID" "$TOR_PID" 2>/dev/null || true
    exit 0
}
trap stop TERM INT

# --- 3. publish the .onion address -------------------------------------------
(
    for _ in $(seq 120); do
        if [ -s "$HS_DIR/hostname" ]; then
            install -m 644 "$HS_DIR/hostname" "$SHARED/hostname"
            echo "=================================================================="
            echo " Onion address: http://$(cat "$HS_DIR/hostname")/"
            echo "=================================================================="
            exit 0
        fi
        sleep 1
    done
    echo "ft_onion: the hidden service did not create its address" >&2
) &

# Stop the container as soon as one of the services stops
wait -n "$NGINX_PID" "$SSHD_PID" "$TOR_PID"
echo "ft_onion: a service stopped, shutting down" >&2
exit 1
