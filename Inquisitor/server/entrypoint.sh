#!/bin/sh
# Create the FTP user and its sample files, then run vsftpd in the foreground.
set -eu

USER=ftpuser
PASS=ftppass

id "$USER" >/dev/null 2>&1 || useradd -m -s /usr/sbin/nologin "$USER"
echo "$USER:$PASS" | chpasswd
# vsftpd's PAM stack rejects users whose shell is not in /etc/shells
grep -qx /usr/sbin/nologin /etc/shells 2>/dev/null || echo /usr/sbin/nologin >> /etc/shells

HOME_DIR="/home/$USER"
mkdir -p "$HOME_DIR/upload" "$HOME_DIR/pub"
echo "The secret quarterly report. Revenue is up and to the right." \
    > "$HOME_DIR/pub/report.txt"
head -c 4096 /dev/urandom > "$HOME_DIR/pub/photo.jpg"
chown -R "$USER:$USER" "$HOME_DIR"
chmod 555 "$HOME_DIR"            # chroot root must not be writable by the user

mkdir -p /var/run/vsftpd/empty

echo "FTP server ready: ftp://$USER@$(hostname -i):21  (password: $PASS)"
exec vsftpd /etc/vsftpd.conf
