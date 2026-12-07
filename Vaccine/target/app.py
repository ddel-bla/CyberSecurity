#!/usr/bin/env python3
"""A deliberately vulnerable web app: the local target for vaccine.

It is a small shop you can browse (open http://localhost:8000). Two backends so
the scanner has two engines to fingerprint:

  GET  /                      home, with links and a search form
  GET  /<engine>/product?id=1 product lookup, numeric injection
  GET  /<engine>/login        a login form
  POST /<engine>/login        login check, string injection
  (engine is 'sqlite' or 'mysql')

Every query is built by string concatenation and SQL errors are shown on the
page: exactly the filtering mistakes the subject asks you to detect. Never
write real code like this; the fix is parameterised queries.
"""

import html
import os
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs

import pymysql

SQLITE_DB = "/data/shop.db"
MYSQL = dict(host=os.environ.get("DB_HOST", "db"), user="root",
             password="root", database="shop", autocommit=True)

SEED_PRODUCTS = [
    (1, "Laptop", "999.00", "Fast and light"),
    (2, "Keyboard", "49.90", "Mechanical, clicky"),
    (3, "Monitor", "199.00", "27 inch, 4K"),
]
SEED_USERS = [
    (1, "admin", "S3cr3t_P4ss!", "admin@shop.local"),
    (2, "alice", "alicepw", "alice@shop.local"),
    (3, "bob", "bobpw", "bob@shop.local"),
]


# ---------------------------------------------------------------------------
# Databases
# ---------------------------------------------------------------------------

def init_sqlite():
    os.makedirs(os.path.dirname(SQLITE_DB), exist_ok=True)
    con = sqlite3.connect(SQLITE_DB)
    cur = con.cursor()
    cur.execute("DROP TABLE IF EXISTS products")
    cur.execute("DROP TABLE IF EXISTS users")
    cur.execute("CREATE TABLE products(id INTEGER, name TEXT, price TEXT, description TEXT)")
    cur.execute("CREATE TABLE users(id INTEGER, username TEXT, password TEXT, email TEXT)")
    cur.executemany("INSERT INTO products VALUES(?,?,?,?)", SEED_PRODUCTS)
    cur.executemany("INSERT INTO users VALUES(?,?,?,?)", SEED_USERS)
    con.commit()
    con.close()


def wait_mysql():
    import time
    for _ in range(60):
        try:
            pymysql.connect(**MYSQL).close()
            return True
        except Exception:
            time.sleep(1)
    return False


def sqlite_query(sql):
    con = sqlite3.connect(SQLITE_DB)
    try:
        cur = con.cursor()
        cur.execute(sql)
        return cur.fetchall()
    finally:
        con.close()


def mysql_query(sql):
    con = pymysql.connect(**MYSQL)
    try:
        cur = con.cursor()
        cur.execute(sql)
        return cur.fetchall()
    finally:
        con.close()


QUERY = {"sqlite": sqlite_query, "mysql": mysql_query}


# ---------------------------------------------------------------------------
# Templating (a small styled site, like a real shop)
# ---------------------------------------------------------------------------

STYLE = """
*{box-sizing:border-box}body{margin:0;font-family:system-ui,Segoe UI,Arial,sans-serif;
background:#0f1221;color:#e7e9f3}a{color:#7cc5ff;text-decoration:none}a:hover{text-decoration:underline}
.topbar{background:#171a2f;border-bottom:1px solid #2a2f52;padding:14px 22px}
.topbar .brand{font-weight:700;font-size:18px;color:#fff}.topbar .brand span{color:#7cc5ff}
.topbar nav{display:inline-block;margin-left:24px}.topbar nav a{margin-right:16px}
main{max-width:860px;margin:0 auto;padding:28px 22px}
h1{font-size:26px}.card{background:#171a2f;border:1px solid #2a2f52;border-radius:12px;padding:18px 20px;margin:16px 0}
.product{border-left:3px solid #7cc5ff;padding:8px 12px;margin:8px 0;background:#12152a;border-radius:6px}
input,select{background:#0f1221;border:1px solid #2a2f52;color:#e7e9f3;padding:8px 10px;border-radius:7px;font-size:14px}
button{background:#7cc5ff;color:#0f1221;border:0;padding:8px 16px;border-radius:7px;font-weight:700;cursor:pointer}
label{display:block;margin:10px 0 4px;font-size:13px;color:#aab}
pre{background:#12152a;border:1px solid #522;color:#ff9a9a;padding:12px;border-radius:8px;overflow:auto}
.badge{display:inline-block;background:#222a4d;color:#9fb3ff;border-radius:999px;padding:3px 10px;font-size:12px;margin-right:6px}
.muted{color:#8a90b5;font-size:13px}.ok{color:#8bffa8}.bad{color:#ff9a9a}
"""


def page(title, body):
    nav = ("<a href='/'>home</a>"
           "<a href='/sqlite/product?id=1'>sqlite shop</a>"
           "<a href='/mysql/product?id=1'>mysql shop</a>"
           "<a href='/sqlite/login'>login</a>")
    return (f"<!doctype html><html lang='en'><head><meta charset='utf-8'>"
            f"<meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>{html.escape(title)}</title><link rel='stylesheet' href='/style.css'></head>"
            f"<body><div class='topbar'><span class='brand'>Vaccine <span>test shop</span></span>"
            f"<nav>{nav}</nav></div><main><h1>{html.escape(title)}</h1>{body}</main></body></html>")


def search_form(engine):
    return (f"<div class='card'><form method='get' action='/{engine}/product'>"
            f"<label>Product id</label>"
            f"<input name='id' value='1' size='40'> <button>Search</button>"
            f"<p class='muted'>Tip: this is the lab target. Try <code>1</code>, "
            f"then <code>1 OR 1=1</code>, then <code>1'</code>.</p></form></div>")


def login_form(engine, message=""):
    return (f"<div class='card'><form method='post' action='/{engine}/login'>"
            f"<label>Username</label><input name='username' value='admin'>"
            f"<label>Password</label><input name='password' type='text' value=''>"
            f"<p><button>Log in</button></p>{message}"
            f"<p class='muted'>Engine: {engine}. Try password "
            f"<code>' OR '1'='1</code>.</p></form></div>")


# ---------------------------------------------------------------------------
# HTTP handler
# ---------------------------------------------------------------------------

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def reply(self, code, title, body):
        out = page(title, body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def send_css(self):
        out = STYLE.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/css; charset=utf-8")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    # -- the vulnerable endpoints ------------------------------------------

    def product(self, engine, params):
        # VULNERABLE: the id is concatenated straight into the SQL (numeric).
        pid = params.get("id", ["1"])[0]
        sql = (f"SELECT id, name, price, description "
               f"FROM products WHERE id = {pid}")
        form = search_form(engine)
        try:
            rows = QUERY[engine](sql)
        except Exception as e:                 # VULNERABLE: the error is echoed
            return self.reply(500, f"{engine} shop - database error",
                              form + f"<pre>{html.escape(str(e))}</pre>")
        if not rows:
            return self.reply(200, f"{engine} shop",
                              form + "<p class='bad'>No product found.</p>")
        items = "".join(
            f"<div class='product'>#{html.escape(str(r[0]))} "
            f"<b>{html.escape(str(r[1]))}</b> &mdash; {html.escape(str(r[2]))} "
            f"&mdash; {html.escape(str(r[3]))}</div>" for r in rows)
        return self.reply(200, f"{engine} shop", form + items)

    def login(self, engine, params, is_post):
        if not is_post:
            return self.reply(200, f"{engine} login", login_form(engine))
        # VULNERABLE: username and password concatenated (string context).
        user = params.get("username", [""])[0]
        pw = params.get("password", [""])[0]
        sql = (f"SELECT id, username FROM users "
               f"WHERE username = '{user}' AND password = '{pw}'")
        try:
            rows = QUERY[engine](sql)
        except Exception as e:
            return self.reply(500, f"{engine} login - database error",
                              login_form(engine, f"<pre>{html.escape(str(e))}</pre>"))
        if rows:
            msg = f"<p class='ok'>Logged in as {html.escape(str(rows[0][1]))}.</p>"
        else:
            msg = "<p class='bad'>Invalid credentials.</p>"
        return self.reply(200, f"{engine} login", login_form(engine, msg))

    def home(self):
        links = "".join(
            f"<div class='product'>#{p[0]} <b>{p[1]}</b> &mdash; {p[2]} "
            f"[<a href='/sqlite/product?id={p[0]}'>sqlite</a> | "
            f"<a href='/mysql/product?id={p[0]}'>mysql</a>]</div>"
            for p in SEED_PRODUCTS)
        body = ("<p class='muted'>A deliberately vulnerable shop, the legal "
                "target for <code>vaccine</code>. Two database backends.</p>"
                "<p><span class='badge'>SQL injection</span>"
                "<span class='badge'>SQLite</span><span class='badge'>MySQL</span></p>"
                f"<div class='card'><h3 style='margin-top:0'>Catalogue</h3>{links}</div>"
                + search_form("sqlite") + login_form("sqlite"))
        return self.reply(200, "Vaccine test shop", body)

    # -- routing -----------------------------------------------------------

    def route(self, params, is_post):
        path = urlsplit(self.path).path.strip("/")
        if path in ("", "index.html"):
            return self.home()
        if path == "style.css":
            return self.send_css()
        parts = path.split("/")
        if len(parts) == 2 and parts[0] in QUERY:
            engine, action = parts
            if action == "product":
                return self.product(engine, params)
            if action == "login":
                return self.login(engine, params, is_post)
        return self.reply(404, "Not found", "<p>Unknown endpoint.</p>")

    def do_GET(self):
        params = parse_qs(urlsplit(self.path).query, keep_blank_values=True)
        self.route(params, is_post=False)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length).decode("utf-8", "replace")
        self.route(parse_qs(body, keep_blank_values=True), is_post=True)


def main():
    init_sqlite()
    print("MySQL ready" if wait_mysql() else "warning: MySQL not reachable")
    print("target listening on :8000")
    ThreadingHTTPServer(("0.0.0.0", 8000), Handler).serve_forever()


if __name__ == "__main__":
    main()
