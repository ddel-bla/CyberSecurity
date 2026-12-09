# Stockholm - the environment where the program runs.
#
# The subject requires a VM or Docker: the program only ever runs inside this
# container, as an unprivileged user, on the sample files of its own
# ~/infection folder. Nothing on the host can be reached (no volume, no
# network: see docker-compose.yml).

FROM debian:bookworm-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends python3 python3-cryptography xxd file less \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --create-home --shell /bin/bash user

COPY stockholm /usr/local/bin/stockholm
COPY tools/    /opt/stockholm/
RUN chmod 755 /usr/local/bin/stockholm /opt/stockholm/*.sh

USER user
WORKDIR /home/user
# Sample files to encrypt (make infection recreates them)
RUN /opt/stockholm/make_infection.sh

# Keep the container running (tini is PID 1 for clean shutdown)
# network_mode: none (see docker-compose.yml) prevents any network access
# No volumes: the program only touches its own ~/infection
CMD ["sleep", "infinity"]
