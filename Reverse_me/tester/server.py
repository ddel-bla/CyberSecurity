#!/usr/bin/env python3
"""Reverse me tester - serves the manual and runs the checks.

GET  /                  the manual (manual/index.html)
GET  /api/checks        every check: its id and the exact command it runs
GET  /api/check/ID      run one check, compare with its expected result
POST /api/run           run one binary with a key typed in the manual
GET  /api/disasm/LEVEL  objdump of one function (?func=main)
GET  /api/info          file type and submitted password of each binary

Every check is a fixed command defined below: the browser only chooses which
one to run by its name, it never sends a command. The manual shows each
command prefixed with "docker exec reverse_me", so the evaluator can run the
very same thing in a terminal. Everything runs inside the container, as the
unprivileged user "rev"; nothing reaches the network.
"""
import json
import os
import re
import shlex
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

ROOT = "/rev"
MANUAL = os.path.join(ROOT, "tester", "manual")
BIN = os.path.join(ROOT, "binary")
TIMEOUT = 60
LEVELS = ("level1", "level2", "level3")


# Each check:
#   cmd     exactly what the manual shows after "docker exec reverse_me"
#   ok      (exit code, output) -> True if the command's own answer is OK
#   expect  "OK" for a normal test; "KO" for a Break step, where the point is
#           that the check notices a wrong submission
CHECKS = {}
for lv in LEVELS:
    CHECKS[lv + "_password"] = dict(
        cmd=["sh", "-c", 'cat %s/password | ./binary/%s; echo "exit $?"' % (lv, lv)],
        ok=lambda rc, out: "Good job." in out and re.search(r"(?m)^exit 0$", out) is not None,
        expect="OK")
    CHECKS[lv + "_wrong"] = dict(
        cmd=["sh", "-c", 'echo wrong_123 | ./binary/%s; echo "exit $?"' % lv],
        ok=lambda rc, out: "Nope." in out and "Good job." not in out,
        expect="OK")
    CHECKS[lv + "_source"] = dict(
        cmd=["rev-compare", lv],
        ok=lambda rc, out: rc == 0, expect="OK")
    CHECKS[lv + "_source_fake"] = dict(
        cmd=["rev-compare", lv, "tester/fake/%s.c" % lv],
        ok=lambda rc, out: rc == 0, expect="KO")
    CHECKS[lv + "_patch"] = dict(
        cmd=["rev-anykey", "bonus/patched/" + lv],
        ok=lambda rc, out: rc == 0, expect="OK")
    CHECKS[lv + "_patch_orig"] = dict(
        cmd=["rev-anykey", "binary/" + lv],
        ok=lambda rc, out: rc == 0, expect="KO")
# patch.sh must refuse anything but the binaries from the intra: here level1
# gets one extra byte, so its sha256 no longer matches.
CHECKS["patch_run_modified"] = dict(
    cmd=["sh", "-c", "rm -rf /tmp/notorig && mkdir /tmp/notorig && cp binary/* /tmp/notorig/"
         " && printf x >> /tmp/notorig/level1 && sh bonus/patch.sh /tmp/notorig /tmp/notorig/out"],
    ok=lambda rc, out: rc == 0, expect="KO")
CHECKS["patch_run"] = dict(
    cmd=["sh", "bonus/patch.sh"],
    ok=lambda rc, out: rc == 0 and len(re.findall(r"level\d: \d+ bytes changed", out)) == 3,
    expect="OK")


def display(check_id):
    return "docker exec reverse_me " + shlex.join(CHECKS[check_id]["cmd"])


def run_check(check_id):
    check = CHECKS[check_id]
    try:
        p = subprocess.run(check["cmd"], cwd=ROOT, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=TIMEOUT)
        out, rc = p.stdout.decode(errors="replace"), p.returncode
    except subprocess.TimeoutExpired:
        out, rc = "[no answer after %d s: stopped]" % TIMEOUT, -1
    result = "OK" if check["ok"](rc, out) else "KO"
    return {
        "id": check_id,
        "command": display(check_id),
        "result": result,                       # what the command itself says
        "expect": check["expect"],
        "passed": result == check["expect"],    # what the manual shows as ✓ / ✗
        "exit_code": rc,
        "output": out.strip()[-8000:],
    }


def run_binary(level, key):
    """Feed one line typed in the manual to an original binary."""
    try:
        p = subprocess.run([os.path.join(BIN, level)], input=(key + "\n").encode(),
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=10)
        return p.stdout.decode(errors="replace"), p.returncode
    except subprocess.TimeoutExpired:
        return "(timeout)", -1


def disasm(path, func):
    try:
        out = subprocess.run(["objdump", "-d", "-M", "intel", "--no-show-raw-insn", path],
                             stdout=subprocess.PIPE, timeout=10).stdout.decode(errors="replace")
    except Exception as e:
        return "(objdump failed: %s)" % e
    lines, grab = [], False
    for ln in out.splitlines():
        if re.match(r"^[0-9a-f]+ <%s>:" % re.escape(func), ln):
            grab = True
        if grab:
            if ln.strip() == "" and lines:
                break
            lines.append(ln)
    return "\n".join(lines) if lines else "(function %s not found)" % func


def read_password(level):
    with open(os.path.join(ROOT, level, "password"), "rb") as f:
        return f.read().rstrip(b"\n").decode(errors="replace")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj))

    def do_POST(self):
        if urlparse(self.path).path != "/api/run":
            return self._json({"error": "not found"}, 404)
        length = int(self.headers.get("Content-Length", 0))
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            body = {}
        level, key = body.get("level", ""), str(body.get("password", ""))
        if level not in LEVELS:
            return self._json({"error": "bad level"}, 400)
        out, code = run_binary(level, key)
        return self._json({"output": out, "code": code, "ok": "Good job." in out})

    def do_GET(self):
        u = urlparse(self.path)
        path = u.path
        if path in ("/", "/index.html"):
            return self._serve_file(os.path.join(MANUAL, "index.html"), "text/html; charset=utf-8")
        if path == "/style.css":
            return self._serve_file(os.path.join(MANUAL, "style.css"), "text/css")
        if path == "/api/checks":
            return self._json({cid: display(cid) for cid in CHECKS})
        if path.startswith("/api/check/"):
            cid = path.rsplit("/", 1)[1]
            if cid not in CHECKS:
                return self._json({"error": "unknown check"}, 404)
            return self._json(run_check(cid))
        m = re.match(r"^/api/disasm/(level[123])$", path)
        if m:
            func = parse_qs(u.query).get("func", ["main"])[0]
            if not re.match(r"^\w+$", func):
                return self._json({"error": "bad func"}, 400)
            return self._json({"disasm": disasm(os.path.join(BIN, m.group(1)), func)})
        if path == "/api/info":
            info = {}
            for lv in LEVELS:
                p = subprocess.run(["file", os.path.join(BIN, lv)], stdout=subprocess.PIPE)
                info[lv] = {"file": p.stdout.decode().split(":", 1)[1].strip(),
                            "password": read_password(lv)}
            return self._json(info)
        return self._json({"error": "not found"}, 404)

    def _serve_file(self, path, ctype):
        try:
            with open(path, "rb") as f:
                self._send(200, f.read(), ctype)
        except OSError:
            self._send(404, b"not found", "text/plain")


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
