# Vaccine - the scanner image (the tool itself).
#
# The tool uses only the Python standard library (urllib). No SQL-injection
# library, no requests, nothing to install beyond Python.

FROM debian:bookworm-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends python3 \
 && rm -rf /var/lib/apt/lists/*

COPY vaccine /usr/local/bin/vaccine
COPY tools/  /opt/vaccine/
RUN chmod 755 /usr/local/bin/vaccine /opt/vaccine/*.sh

WORKDIR /root
CMD ["sleep", "infinity"]
