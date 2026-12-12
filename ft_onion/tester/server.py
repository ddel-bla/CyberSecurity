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
import shlex
import signal
import subprocess
import sys
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

PORT = 8080
MANUAL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "manual")
TOR_LOG = "/var/log/tor/notices.log"
# A check gives up after TIMEOUT seconds. Once the service is reachable a check
# takes a few seconds, so a short limit is enough, and a stopped or broken
# service shows KO quickly instead of making the evaluator wait minutes.
TIMEOUT = 30

SSH_BATCH = ["-o", "BatchMode=yes"]   # never wait for a password prompt

# "Only index.html exists": path -> accepted HTTP status codes. The useful ones
# exist on the disk of the container but outside the web folder: if any of them
# were served, files would leak, which a made-up name cannot show.
PATHS = {
    "/": ["200"],
    "/index.html": ["200"],
    "/secret.html": ["404"],            # does not exist anywhere
    "/etc/passwd": ["404"],             # exists, but outside root
    "/.git/config": ["403"],            # hidden file: "location ~ /\." denies it
    "/../../etc/passwd": ["400", "404"],  # path traversal out of root
}

# Each check:
#   cmd   exactly the command the manual shows for the terminal, after
#         "docker exec ft_onion_tester": the button and the evaluator run the same thing
#   ok    test on (exit code, output): True = OK, False = KO
#   keys  regex of the output lines that decide the result; the manual shows
#         only those lines (the full output stays one click away)
CHECKS = {
    # ---- HTTP ---------------------------------------------------------------
    "http_page": dict(
        cmd=["onion-curl", "-sS", "-i"],
        ok=lambda rc, out: rc == 0 and re.search(r"(?m)^HTTP/\S+ 200", out) is not None
        and "ft_onion" in out and re.search(r"(?im)^server: nginx\s*$", out) is not None,
        keys=r"^HTTP/|^[Ss]erver:|<title>",
    ),
    "http_paths": dict(
        cmd=["onion-status", *PATHS],
        ok=lambda rc, out: rc == 0 and all(
            re.search(rf"(?m)^({'|'.join(codes)}) {re.escape(path)}$", out)
            for path, codes in PATHS.items()),
        keys=r"^\d{3} /",
    ),
    # POST to a path that does not exist: only the "if ($request_method ...)"
    # rule answers 405 there. Without it, try_files answers 404 first. (POST /
    # would prove nothing: Nginx refuses POST on a static file with 405 anyway.)
    "http_post": dict(
        cmd=["onion-curl", "-sS", "-i", "-X", "POST", "/nope"],
        ok=lambda rc, out: re.search(r"(?m)^HTTP/\S+ 405", out) is not None,
        keys=r"^HTTP/",
    ),
    "http_direct": dict(
        cmd=["curl", "-sS", "--max-time", "5", "http://ft_onion/"],
        ok=lambda rc, out: rc != 0,
        keys=r"^curl: |<title>",
    ),
    # ---- SSH ----------------------------------------------------------------
    "ssh_login": dict(
        cmd=["onion-ssh", *SSH_BATCH, "--", "whoami"],
        ok=lambda rc, out: rc == 0 and re.search(r"(?m)^onion$", out) is not None,
        keys=r"^onion$|Permission denied",
    ),
    "ssh_algos": dict(
        cmd=["onion-ssh", "-v", *SSH_BATCH, "--", "true"],
        ok=lambda rc, out: rc == 0 and re.search(r'Authenticated .* using "publickey"', out) is not None,
        keys=r"remote software version|kex: algorithm:|kex: host key algorithm|kex: server->client cipher|Authenticated |Permission denied",
    ),
    "ssh_password": dict(
        cmd=["onion-ssh", *SSH_BATCH, "-o", "PubkeyAuthentication=no", "--", "true"],
        ok=lambda rc, out: rc != 0 and "Permission denied (publickey)" in out,
        keys=r"Permission denied|^onion$",
    ),
    "ssh_root": dict(
        cmd=["onion-ssh", *SSH_BATCH, "-l", "root", "--", "true"],
        ok=lambda rc, out: rc != 0 and "Permission denied" in out,
        keys=r"Permission denied",
    ),
    "ssh_forward": dict(
        cmd=["onion-ssh", *SSH_BATCH, "-o", "ExitOnForwardFailure=yes",
             "-R", "9999:127.0.0.1:80", "-N"],
        ok=lambda rc, out: rc != 0 and "forwarding failed" in out,
        keys=r"forwarding failed|Permission denied",
    ),
    "ssh_cipher": dict(
        # aes128-ctr, not a CBC cipher: OpenSSH 9.2 already refuses CBC by
        # default, so only a cipher that a default sshd accepts proves Ciphers
        cmd=["onion-ssh", *SSH_BATCH, "-c", "aes128-ctr", "--", "true"],
        ok=lambda rc, out: rc != 0 and "no matching cipher" in out,
        keys=r"no matching cipher|Permission denied",
    ),
    "ssh_kex": dict(
        cmd=["onion-ssh", *SSH_BATCH, "-o", "KexAlgorithms=diffie-hellman-group14-sha256", "--", "true"],
        ok=lambda rc, out: rc != 0 and "no matching key exchange" in out,
        keys=r"no matching key exchange|Permission denied",
    ),
}

# Lines that explain a failure whatever the check (shown as key lines too)
ERROR_KEYS = r"timed out|Could not resolve|Connection refused|Connection closed|No route|no answer after|Host key verification"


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


def onion_address():
    """(address, mtime) of /shared/hostname. The ft_onion container rewrites the
    file at every start, so a new mtime means the service was restarted."""
    try:
        with open("/shared/hostname", encoding="utf-8") as f:
            return f.read().strip() or None, os.fstat(f.fileno()).st_mtime
    except OSError:
        return None, None


# The address being known does not mean the service can be reached yet: after
# a start, Tor still has to publish the new descriptor of the hidden service
# (until then the network only knows the old one, whose introduction points no
# longer exist). This thread fetches the page through Tor until it works, and
# starts again every time the service restarts.
reachable = {"key": None, "ok": False}


def watch_service():
    while True:
        try:
            key = onion_address()
            if key != reachable["key"]:
                reachable.update(key=key, ok=False)
            if key[0] and not reachable["ok"] and tor_bootstrap()[0] == 100:
                proc = subprocess.run(
                    ["curl", "-s", "-o", "/dev/null", "--max-time", "130",
                     "--socks5-hostname", "127.0.0.1:9050", f"http://{key[0]}/"],
                    capture_output=True)
                if proc.returncode == 0 and onion_address() == key:
                    reachable["ok"] = True
                    print(f"tester: hidden service reachable through Tor ({key[0]})", flush=True)
        except Exception as e:  # keep watching: the thread must never die
            print(f"tester: reachability check failed: {e}", flush=True)
        time.sleep(5)


def status():
    pct, msg = tor_bootstrap()
    key = onion_address()
    return {
        "tor_percent": pct,
        "tor_message": msg,
        "onion": key[0],
        # only if the check was done for this start of the service
        "reachable": bool(key[0]) and reachable["ok"] and reachable["key"] == key,
        "key": os.path.isfile("/shared/id_ed25519"),
        "check_timeout": TIMEOUT,
    }


def run_check(check_id):
    cmd = CHECKS[check_id]["cmd"]
    start = time.time()
    # Own process group: on timeout the whole group is killed, including the
    # netcat that ssh starts as ProxyCommand (killing only ssh would leave nc
    # holding the output pipe open, and the check would never return).
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, errors="replace", start_new_session=True)
    try:
        out, _ = proc.communicate(timeout=TIMEOUT)
        rc = proc.returncode
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        out, _ = proc.communicate()
        rc = -1
        out = (out or "") + f"\n[no answer after {TIMEOUT} s: the check was stopped]"
    return summarize(check_id, rc, out, time.time() - start)


def summarize(check_id, rc, out, seconds):
    """The answer sent to the manual: OK/KO, the key lines and the full output."""
    check = CHECKS[check_id]
    out = out.strip()
    lines = [line.rstrip() for line in out.splitlines()]
    keys = [line for line in lines
            if re.search(check["keys"], line) or re.search(ERROR_KEYS, line)]
    if not keys:                       # nothing recognised: show the end of the output
        keys = [line for line in lines if line.strip()][-3:]
    return {
        "id": check_id,
        "command": "docker exec ft_onion_tester " + shlex.join(check["cmd"]),
        "passed": bool(check["ok"](rc, out)),
        "exit_code": rc,
        "seconds": round(seconds, 1),
        "keys": keys[:8],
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

    def end_headers(self):
        # The manual changes with the project: never let the browser show an old copy
        if not self.path.startswith("/api/"):
            self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, fmt, *args):
        if self.path.startswith("/api/check/"):
            super().log_message(fmt, *args)


if __name__ == "__main__":
    # As PID 1 of the container, Python ignores SIGTERM unless it has a handler:
    # without this, "docker stop" waits 10 s and then kills the container.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    threading.Thread(target=watch_service, daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
