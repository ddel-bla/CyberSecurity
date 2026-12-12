# ft_onion tester - everything the evaluator needs, so nothing has to be
# installed on the evaluation machine:
#   - a Tor client (SOCKS proxy on port 9050)
#   - a gateway on port 8081 to open the .onion site in any browser
#   - curl and ssh already configured to go through Tor
#   - the manual with live checks on port 8080

FROM debian:bookworm-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      tor curl ca-certificates openssh-client netcat-openbsd socat python3 \
 && rm -rf /var/lib/apt/lists/*

COPY torrc       /etc/tor/torrc
COPY ssh_config  /root/.ssh/config
COPY bin/        /usr/local/bin/
COPY server.py   /opt/tester/server.py
COPY manual/     /opt/tester/manual/
COPY entrypoint.sh /entrypoint.sh
RUN chmod 700 /root/.ssh && chmod 600 /root/.ssh/config \
 && chmod 755 /usr/local/bin/onion /usr/local/bin/onion-curl /usr/local/bin/onion-status \
             /usr/local/bin/onion-ssh /entrypoint.sh

CMD ["/entrypoint.sh"]
