#!/usr/bin/env python3
"""Small HTTP server for the Reverse me manual.

Serves the static manual and a few JSON endpoints that run the binaries,
compile the submitted source.c, apply the bonus patches and show the
disassembly. Everything runs locally inside the container; nothing reaches
the network.
"""
import json
import os
import re
import subprocess
import shutil
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

ROOT = "/rev"
MANUAL = os.path.join(ROOT, "tester", "manual")
BIN = os.path.join(ROOT, "binary")
PATCHED = os.path.join(ROOT, "bonus", "patched")
TIMEOUT = 10

LEVELS = ("level1", "level2", "level3")


def run_binary(path, password):
    """Feed one line to a crackme, return (stdout, exit code)."""
    try:
        p = subprocess.run(
            [path],
            input=(password + "\n").encode(),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=TIMEOUT,
        )
        return p.stdout.decode(errors="replace"), p.returncode
    except subprocess.TimeoutExpired:
        return "(timeout)", -1
    except OSError as e:
        return "(cannot run: %s)" % e, -1


def passed(out):
    return "Good job." in out


def read_password(level):
    with open(os.path.join(ROOT, level, "password"), "rb") as f:
        return f.read().rstrip(b"\n").decode(errors="replace")


def compile_source(level):
    """Compile level/source.c; 32-bit for level1/level2. Returns (ok, path|err)."""
    src = os.path.join(ROOT, level, "source.c")
    if not os.path.exists(src):
        return False, "source.c not found"
    out = tempfile.mktemp(prefix=level + "_")
    cmd = ["gcc", "-w", "-o", out, src]
    if level in ("level1", "level2"):
        cmd.insert(1, "-m32")
    p = subprocess.run(cmd, stderr=subprocess.PIPE, timeout=30)
    if p.returncode != 0:
        return False, p.stderr.decode(errors="replace")
    return True, out


def disasm(path, func="main"):
    try:
        out = subprocess.run(
            ["objdump", "-d", "-M", "intel", "--no-show-raw-insn", path],
            stdout=subprocess.PIPE, timeout=TIMEOUT,
        ).stdout.decode(errors="replace")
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


# ---- checks: each returns a dict {name, ok, detail} ----

def check_password(level):
    pw = read_password(level)
    out, code = run_binary(os.path.join(BIN, level), pw)
    return {
        "ok": passed(out),
        "detail": "password = %r\n%s(exit %d)" % (pw, out, code),
    }


def check_wrong(level):
    out, code = run_binary(os.path.join(BIN, level), "definitely_wrong_000")
    return {
        "ok": (not passed(out)) and "Nope." in out,
        "detail": "wrong input -> %s(exit %d)" % (out, code),
    }


def check_source(level):
    ok, res = compile_source(level)
    if not ok:
        return {"ok": False, "detail": "compile error:\n" + res}
    tests = [read_password(level), "wrong_123", "", "0", "42"]
    lines, allmatch = [], True
    for t in tests:
        o1, c1 = run_binary(os.path.join(BIN, level), t)
        o2, c2 = run_binary(res, t)
        same = (passed(o1) == passed(o2))
        allmatch = allmatch and same
        lines.append("  %-20r orig=%-10s source=%-10s %s" % (
            t, "GOOD" if passed(o1) else "nope",
            "GOOD" if passed(o2) else "nope",
            "ok" if same else "DIFF"))
    os.remove(res)
    return {"ok": allmatch, "detail": "source.c vs original:\n" + "\n".join(lines)}


def check_patch(level):
    path = os.path.join(PATCHED, level)
    if not os.path.exists(path):
        return {"ok": False, "detail": "patched binary missing (run patch.sh)"}
    inputs = ["", "anything", "WRONG", read_password(level)]
    lines, allgood = [], True
    for t in inputs:
        out, code = run_binary(path, t)
        g = passed(out)
        allgood = allgood and g
        lines.append("  %-20r -> %s" % (t, "Good job." if g else out.strip()))
    return {"ok": allgood, "detail": "patched accepts any input:\n" + "\n".join(lines)}


CHECKS = {
    "password": check_password,
    "wrong": check_wrong,
    "source": check_source,
    "patch": check_patch,
}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        u = urlparse(self.path)
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length) if length else b"{}"
        try:
            body = json.loads(raw or b"{}")
        except ValueError:
            body = {}
        if u.path == "/api/run":
            level = body.get("level", "")
            pw = body.get("password", "")
            if level not in LEVELS:
                return self._send(400, json.dumps({"error": "bad level"}))
            out, code = run_binary(os.path.join(BIN, level), pw)
            return self._send(200, json.dumps({
                "output": out, "code": code, "ok": passed(out)}))
        return self._send(404, json.dumps({"error": "not found"}))

    def do_GET(self):
        u = urlparse(self.path)
        path = u.path
        if path == "/" or path == "/index.html":
            return self._serve_file(os.path.join(MANUAL, "index.html"), "text/html")
        if path == "/style.css":
            return self._serve_file(os.path.join(MANUAL, "style.css"), "text/css")
        if path.startswith("/api/check/"):
            m = re.match(r"^/api/check/(level[123])/(\w+)$", path)
            if not m:
                return self._send(400, json.dumps({"error": "bad check"}))
            level, name = m.group(1), m.group(2)
            fn = CHECKS.get(name)
            if not fn:
                return self._send(400, json.dumps({"error": "unknown check"}))
            try:
                res = fn(level)
            except Exception as e:
                res = {"ok": False, "detail": "error: %s" % e}
            res["level"], res["check"] = level, name
            return self._send(200, json.dumps(res))
        if path.startswith("/api/disasm/"):
            m = re.match(r"^/api/disasm/(level[123])$", path)
            if not m:
                return self._send(400, json.dumps({"error": "bad level"}))
            level = m.group(1)
            q = parse_qs(u.query)
            func = q.get("func", ["main"])[0]
            if not re.match(r"^\w+$", func):
                return self._send(400, json.dumps({"error": "bad func"}))
            return self._send(200, json.dumps({
                "disasm": disasm(os.path.join(BIN, level), func)}))
        if path == "/api/info":
            info = {}
            for lv in LEVELS:
                p = subprocess.run(["file", os.path.join(BIN, lv)],
                                   stdout=subprocess.PIPE).stdout.decode()
                info[lv] = {"file": p.split(":", 1)[1].strip(),
                            "password": read_password(lv)}
            return self._send(200, json.dumps(info))
        return self._send(404, json.dumps({"error": "not found"}))

    def _serve_file(self, path, ctype):
        try:
            with open(path, "rb") as f:
                self._send(200, f.read(), ctype)
        except OSError:
            self._send(404, b"not found", "text/plain")


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("0.0.0.0", 8000), Handler)
    srv.serve_forever()
