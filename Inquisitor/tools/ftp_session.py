#!/usr/bin/env python3
"""A small FTP client used by the tests, run on the victim.

It logs in and exercises the commands that carry file names (RETR to download,
STOR to upload), so inquisitor has something to sniff on the control channel.
Each step is best-effort: even if the data transfer hiccups, the command has
already crossed port 21, which is what matters here.

    ftp_session.py <server-ip> [user] [password]
"""

import ftplib
import io
import sys


def main():
    host = sys.argv[1] if len(sys.argv) > 1 else "10.42.0.10"
    user = sys.argv[2] if len(sys.argv) > 2 else "ftpuser"
    password = sys.argv[3] if len(sys.argv) > 3 else "ftppass"

    ftp = ftplib.FTP()
    ftp.connect(host, 21, timeout=10)
    ftp.login(user, password)           # sends USER and PASS in clear text
    print("logged in:", ftp.getwelcome())

    try:
        ftp.cwd("pub")
    except ftplib.all_errors as e:
        print("cwd failed:", e)

    buf = io.BytesIO()
    try:
        ftp.retrbinary("RETR report.txt", buf.write)   # download
        print("downloaded report.txt:", len(buf.getvalue()), "bytes")
    except ftplib.all_errors as e:
        print("retr failed:", e)

    try:
        ftp.cwd("/upload")
        ftp.storbinary("STOR loot.txt", io.BytesIO(b"exfiltrated data\n"))  # upload
        print("uploaded loot.txt")
    except ftplib.all_errors as e:
        print("stor failed:", e)

    try:
        ftp.quit()
    except ftplib.all_errors:
        ftp.close()


if __name__ == "__main__":
    main()
