# Inquisitor - the attacker/victim image.
#
# The same image is used for the attacker (which runs inquisitor) and the
# victim (which runs an FTP client). It only needs Python 3 (standard library)
# plus a few tools used by the tests: an FTP client and iproute2 to read the
# ARP tables.

FROM debian:bookworm-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
        python3 iproute2 iputils-ping ftp lftp procps \
 && rm -rf /var/lib/apt/lists/*

COPY inquisitor /usr/local/bin/inquisitor
COPY tools/     /opt/inquisitor/
RUN chmod 755 /usr/local/bin/inquisitor /opt/inquisitor/*.sh /opt/inquisitor/*.py

WORKDIR /root
CMD ["sleep", "infinity"]
