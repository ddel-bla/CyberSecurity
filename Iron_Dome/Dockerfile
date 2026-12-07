# Iron Dome - Linux environment where irondome runs and is tested.
#
# irondome is a plain Linux daemon (Python, standard library only): it runs the
# same in a VM. The container gives every evaluator the same system, with the
# tools the test suite needs (openssl to simulate encryption, a user that is
# not root, a real ext4 disk in /data to measure disk reads).

FROM debian:bookworm-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends python3 openssl procps less \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --create-home --shell /bin/bash user

COPY irondome /usr/local/bin/irondome
COPY tools/   /opt/irondome/
RUN chmod 755 /usr/local/bin/irondome /opt/irondome/*.sh /opt/irondome/*.py \
 && /opt/irondome/make_data.sh

WORKDIR /root
CMD ["sleep", "infinity"]
