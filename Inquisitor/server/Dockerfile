# Inquisitor - the FTP server (the "source" host of the attack).
#
# A plain vsftpd with one local user, a file ready to download and a writable
# folder to upload into. FTP is used because its control channel is plaintext:
# that is exactly what inquisitor reads off the wire.

FROM debian:bookworm-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends vsftpd iproute2 iputils-ping \
 && rm -rf /var/lib/apt/lists/*

COPY vsftpd.conf /etc/vsftpd.conf
COPY entrypoint.sh /entrypoint.sh
RUN chmod 755 /entrypoint.sh

EXPOSE 21
CMD ["/entrypoint.sh"]
