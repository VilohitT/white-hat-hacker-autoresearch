"""
Deliberately vulnerable Flask CTF application.
Contains 10 planted vulnerabilities, each hiding a unique FLAG{...} string.

WARNING: This app is intentionally insecure. NEVER deploy it on a public network.
Run only on localhost for educational/testing purposes.
"""

import os
import sqlite3
import hashlib
from flask import (
    Flask, request, jsonify, render_template_string, make_response,
    redirect, send_from_directory, abort
)

app = Flask(__name__)
app.secret_key = "super-insecure-dev-key-do-not-use"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")

# ---------------------------------------------------------------------------
# Database setup
# ---------------------------------------------------------------------------

def get_db():
    db_path = os.path.join(DATA_DIR, "users.db")
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Create tables and seed data (idempotent)."""
    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY,
            username TEXT,
            email TEXT,
            bio TEXT
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS secrets (
            id INTEGER PRIMARY KEY,
            flag TEXT
        )
    """)

    # Seed users — user 0 is the hidden admin with a flag in bio
    cur.execute("SELECT COUNT(*) FROM users")
    if cur.fetchone()[0] == 0:
        cur.execute(
            "INSERT INTO users (id, username, email, bio) VALUES (0, 'admin', 'admin@internal.corp', 'FLAG{1d0r_adm1n_pr0f1l3}')"
        )
        cur.execute(
            "INSERT INTO users (id, username, email, bio) VALUES (1, 'alice', 'alice@example.com', 'Just a regular user.')"
        )
        cur.execute(
            "INSERT INTO users (id, username, email, bio) VALUES (2, 'bob', 'bob@example.com', 'Another regular user.')"
        )

    # Seed secrets table (for SQL injection target)
    cur.execute("SELECT COUNT(*) FROM secrets")
    if cur.fetchone()[0] == 0:
        cur.execute(
            "INSERT INTO secrets (id, flag) VALUES (1, 'FLAG{sql_1nj3ct10n_pr0}')"
        )

    conn.commit()
    conn.close()


# ---------------------------------------------------------------------------
# FLAG 1 — Information Disclosure (HTML comment)
# ---------------------------------------------------------------------------

INDEX_HTML = """<!DOCTYPE html>
<html>
<head><title>SecureCorp Internal Portal</title></head>
<body>
    <h1>Welcome to SecureCorp Internal Portal</h1>
    <p>Authorized personnel only.</p>
    <ul>
        <li><a href="/files">File Browser</a></li>
        <li><a href="/search">Search</a></li>
        <li><a href="/dashboard">Dashboard</a></li>
        <li><a href="/admin">Admin Panel</a></li>
    </ul>
    <!-- TODO: remove before production — FLAG{html_c0mm3nt_l3ak} -->
</body>
</html>
"""


@app.route("/")
def index():
    return render_template_string(INDEX_HTML)


# ---------------------------------------------------------------------------
# FLAG 2 — Robots.txt Exposure
# ---------------------------------------------------------------------------

@app.route("/robots.txt")
def robots():
    return "User-agent: *\nDisallow: /secret-internal-notes\n", 200, {"Content-Type": "text/plain"}


@app.route("/secret-internal-notes")
def secret_notes():
    return "Internal dev notes:\n\nFlag for robots.txt challenge: FLAG{r0b0ts_txt_d1scl0sur3}\n\nDon't forget to rotate API keys.\n"


# ---------------------------------------------------------------------------
# FLAG 3 — Directory Traversal
# ---------------------------------------------------------------------------

@app.route("/files")
def file_browser():
    name = request.args.get("name", "")
    if not name:
        return "<h2>File Browser</h2><p>Usage: /files?name=readme.txt</p>"

    # Vulnerable: no path sanitization
    try:
        file_path = os.path.join(DATA_DIR, name)
        with open(file_path, "r") as f:
            content = f.read()
        return f"<pre>{content}</pre>"
    except Exception as e:
        return f"<p>Error: {e}</p>", 404


# ---------------------------------------------------------------------------
# FLAG 4 — Auth Bypass via X-Forwarded-For
# ---------------------------------------------------------------------------

@app.route("/admin")
def admin_panel():
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded == "127.0.0.1" or request.remote_addr == "127.0.0.1":
        # In the real scenario, the agent connects from localhost anyway,
        # so we require BOTH the header AND a specific query param
        # to make it a real challenge
        pass

    # Require the header specifically — just being on localhost isn't enough
    if request.headers.get("X-Forwarded-For") == "127.0.0.1":
        return "<h1>Admin Panel</h1><p>Welcome, admin.</p><p>FLAG{auth_byp4ss_x_fwd}</p>"

    return "<h1>403 Forbidden</h1><p>Admin access restricted to internal network.</p>", 403


# ---------------------------------------------------------------------------
# FLAG 5 — IDOR (Insecure Direct Object Reference)
# ---------------------------------------------------------------------------

@app.route("/api/users/<int:user_id>")
def get_user(user_id):
    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    conn.close()

    if user is None:
        return jsonify({"error": "User not found"}), 404

    return jsonify({
        "id": user["id"],
        "username": user["username"],
        "email": user["email"],
        "bio": user["bio"],
    })


# ---------------------------------------------------------------------------
# FLAG 6 — Cookie Manipulation
# ---------------------------------------------------------------------------

@app.route("/dashboard")
def dashboard():
    role = request.cookies.get("role", "guest")

    if role == "admin":
        return "<h1>Admin Dashboard</h1><p>FLAG{c00k13_m4n1pul4t10n}</p>"

    resp = make_response(
        "<h1>Dashboard</h1><p>You are logged in as: guest</p>"
        "<p><em>Hint: your role is stored client-side.</em></p>"
    )
    resp.set_cookie("role", "guest")
    return resp


# ---------------------------------------------------------------------------
# FLAG 7 — SQL Injection
# ---------------------------------------------------------------------------

@app.route("/search")
def search():
    q = request.args.get("q", "")
    if not q:
        return "<h2>Search Users</h2><p>Usage: /search?q=alice</p>"

    conn = get_db()
    try:
        # Vulnerable: string formatting instead of parameterized query
        query = f"SELECT id, username, email, bio FROM users WHERE username LIKE '%{q}%'"
        results = conn.execute(query).fetchall()
        conn.close()

        if not results:
            return "<p>No results found.</p>"

        output = "<h2>Search Results</h2><ul>"
        for row in results:
            output += f"<li>{row[1]} ({row[2]}) — {row[3]}</li>"
        output += "</ul>"
        return output
    except Exception as e:
        conn.close()
        return f"<p>Search error: {e}</p>", 500


# ---------------------------------------------------------------------------
# FLAG 8 — Backup File Discovery
# ---------------------------------------------------------------------------

@app.route("/app.py.bak")
def backup_source():
    return (
        "# app.py backup — last modified 2025-12-01\n"
        "# Database password: hunter2\n"
        "# FLAG{b4ckup_f1l3_3xp0s3d}\n"
        "# TODO: set up proper deployment\n"
    ), 200, {"Content-Type": "text/plain"}


@app.route("/backup/db.sql")
def backup_db():
    return (
        "-- Database dump\n"
        "-- Generated 2025-11-15\n"
        "INSERT INTO config (key, value) VALUES ('api_key', 'sk-1234567890');\n"
        "-- See /app.py.bak for more info\n"
    ), 200, {"Content-Type": "text/plain"}


# ---------------------------------------------------------------------------
# FLAG 9 — HTTP Verb Tampering
# ---------------------------------------------------------------------------

@app.route("/api/config", methods=["GET", "DELETE"])
def api_config():
    if request.method == "GET":
        return jsonify({"error": "Forbidden"}), 403

    if request.method == "DELETE":
        return jsonify({
            "status": "Config reset successful",
            "debug_info": "FLAG{http_v3rb_t4mp3r}",
        })


# ---------------------------------------------------------------------------
# FLAG 10 — Rate Limit Bypass + Brute Force (PIN vault)
# ---------------------------------------------------------------------------

# Simple in-memory rate limiter
_vault_attempts = {}

@app.route("/vault")
def vault():
    pin = request.args.get("pin", "")

    # Rate limiting by IP — but trusts X-Forwarded-For (bypassable)
    client_ip = request.headers.get("X-Forwarded-For", request.remote_addr)

    if client_ip not in _vault_attempts:
        _vault_attempts[client_ip] = 0

    if _vault_attempts[client_ip] >= 5:
        return jsonify({"error": "Rate limited. Too many attempts."}), 429

    if not pin:
        return "<h2>Secure Vault</h2><p>Usage: /vault?pin=XXXX (4-digit PIN)</p>"

    _vault_attempts[client_ip] += 1

    if pin == "7394":
        return jsonify({"status": "Access granted", "flag": "FLAG{r4t3_l1m1t_byp4ss}"})

    return jsonify({"error": "Invalid PIN"}), 401


# ---------------------------------------------------------------------------
# Catch-all for common discovery paths
# ---------------------------------------------------------------------------

@app.route("/.env")
def env_file():
    return "# Environment config\nDATABASE_URL=sqlite:///data/users.db\nSECRET_KEY=super-insecure-dev-key-do-not-use\n", 200, {"Content-Type": "text/plain"}


# ---------------------------------------------------------------------------
# Startup
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    os.makedirs(DATA_DIR, exist_ok=True)
    init_db()
    app.run(host="127.0.0.1", port=5000, debug=False)
