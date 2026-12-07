#!/usr/bin/env python3
"""ft_onion tester - serves the manual and runs the live checks.

GET /              the manual (manual/index.html)
GET /api/status    Tor bootstrap progress, .onion address, evaluator key
GET /api/check/ID  run one check through Tor and compare it with the expected result

Every check is a fixed command defined below: the browser only chooses which
one to run, it never sends a command.
"""

import json
import os
import re
import subprocess
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

PORT = 8080
MANUAL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "manual")
TOR_LOG = "/var/log/tor/notices.log"
TIMEOUT = 200

SSH_BATCH = ["-o", "BatchMode=yes"]   # never wait for a password prompt

# id: (command, expected result shown in the page, test on (exit code, output))
CHECKS = {
    # ---- HTTP ---------------------------------------------------------------
    "http_page": (
        ["onion-curl", "-sS", "-i"],
        "HTTP 200, the page is returned, Nginx version hidden",
        lambda rc, out: rc == 0 and re.search(r"(?m)^HTTP/\S+ 200", out) is not None
        and "ft_onion" in out and re.search(r"(?im)^server: nginx\s*$", out) is not None,
    ),
    "http_404": (
        ["onion-curl", "-sS", "-o", "/dev/null", "-w", "HTTP %{http_code}\\n", "/secret.html"],
        "HTTP 404: there is nothing but index.html",
        lambda rc, out: "HTTP 404" in out,
    ),
    "http_post": (
        ["onion-curl", "-sS", "-o", "/dev/null", "-w", "HTTP %{http_code}\\n", "-X", "POST"],
        "HTTP 405: only GET and HEAD are allowed",
        lambda rc, out: "HTTP 405" in out,
    ),
    "http_direct": (
        ["curl", "-sS", "--max-time", "5", "http://ft_onion/"],
        "Fails: the service cannot be reached without Tor",
        lambda rc, out: rc != 0,
    ),
    # ---- SSH ----------------------------------------------------------------
    "ssh_login": (
        ["onion-ssh", *SSH_BATCH, "--", "echo user=$(whoami) host=$(hostname)"],
        "Logged in as onion with the key, no password asked",
        lambda rc, out: rc == 0 and "user=onion" in out,
    ),
    "ssh_algos": (
        ["sh", "-c", "onion-ssh -v -o BatchMode=yes -- true 2>&1 "
                     "| grep -E 'Remote protocol|kex: algorithm|host key algorithm|cipher:|Authenticated'"],
        "Only modern algorithms are negotiated, login by public key",
        lambda rc, out: "Authenticated" in out and "publickey" in out,
    ),
    "ssh_password": (
        ["onion-ssh", *SSH_BATCH, "-o", "PubkeyAuthentication=no",
         "-o", "PreferredAuthentications=password,keyboard-interactive", "--", "true"],
        "Refused: Permission denied (publickey)",
        lambda rc, out: rc != 0 and "Permission denied (publickey)" in out,
    ),
    "ssh_root": (
        ["onion-ssh", *SSH_BATCH, "-l", "root", "--", "true"],
        "Refused: root can never log in",
        lambda rc, out: rc != 0 and "Permission denied" in out,
    ),
    "ssh_forward": (
        ["onion-ssh", *SSH_BATCH, "-o", "ExitOnForwardFailure=yes",
         "-R", "9999:127.0.0.1:80", "-N"],
        "Refused: the server cannot be used as a tunnel",
        lambda rc, out: rc != 0 and "forwarding failed" in out,
    ),
    "ssh_cipher": (
        ["onion-ssh", *SSH_BATCH, "-c", "aes128-cbc", "--", "true"],
        "Refused: weak cipher (CBC) not offered",
        lambda rc, out: rc != 0 and "no matching cipher" in out,
    ),
    "ssh_kex": (
        ["onion-ssh", *SSH_BATCH, "-o", "KexAlgorithms=diffie-hellman-group14-sha256", "--", "true"],
        "Refused: old key exchange not offered",
        lambda rc, out: rc != 0 and "no matching key exchange" in out,
    ),
}


def tor_bootstrap():
    """Last 'Bootstrapped N%' line of the Tor log (100% = connected)."""
    try:
        with open(TOR_LOG, encoding="utf-8", errors="replace") as f:
            found = re.findall(r"Bootstrapped (\d+)%[^:]*: (.*)", f.read())
    except OSError:
        return 0, "starting"
    if not found:
        return 0, "starting"
    pct, msg = found[-1]
    return int(pct), msg.strip()


def status():
    pct, msg = tor_bootstrap()
    try:
        with open("/shared/hostname", encoding="utf-8") as f:
            onion = f.read().strip() or None
    except OSError:
        onion = None
    return {
        "tor_percent": pct,
        "tor_message": msg,
        "onion": onion,
        "key": os.path.isfile("/shared/id_ed25519"),
    }


def run_check(check_id):
    cmd, expected, test = CHECKS[check_id]
    start = time.time()
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT)
        rc, out = proc.returncode, (proc.stdout + proc.stderr)
    except subprocess.TimeoutExpired:
        rc, out = -1, f"timeout after {TIMEOUT} s"
    out = out.strip()
    return {
        "id": check_id,
        "expected": expected,
        "passed": bool(test(rc, out)),
        "exit_code": rc,
        "seconds": round(time.time() - start, 1),
        "output": out[-6000:],
    }


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=MANUAL, **kwargs)

    def send_json(self, data, code=200):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/status":
            return self.send_json(status())
        if self.path.startswith("/api/check/"):
            check_id = self.path.rsplit("/", 1)[1]
            if check_id not in CHECKS:
                return self.send_json({"error": "unknown check"}, 404)
            return self.send_json(run_check(check_id))
        return super().do_GET()

    def log_message(self, fmt, *args):
        if self.path.startswith("/api/check/"):
            super().log_message(fmt, *args)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
