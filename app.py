"""HelpDesk Ticket System - Flask + SQLite, built for Android/Termux.

Demo users (change before real use):
  admin / admin123   (admin)
  tech  / tech123    (technician)
  user  / user123    (requester)
Run:  python app.py   ->  http://127.0.0.1:5002
"""
import os
import sqlite3
from datetime import datetime, timedelta
from functools import wraps
from html import escape

from flask import Flask, g, jsonify, redirect, render_template_string, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("HELPDESK_DB", os.path.join(BASE, "helpdesk.db"))
app = Flask(__name__)
app.secret_key = os.environ.get("HELPDESK_SECRET", "dev-only-change-me")

STATUSES = ["Open", "In Progress", "On Hold", "Resolved", "Closed"]
PRIORITIES = ["Low", "Medium", "High", "Critical"]
CATEGORIES = ["Desktop", "Laptop", "Printer", "Network", "Software", "Account", "Facility", "Other"]
SLA_HOURS = {"Critical": 4, "High": 8, "Medium": 24, "Low": 72}


def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys=ON")
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users(
          id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL,
          password_hash TEXT NOT NULL, role TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS assets(
          id INTEGER PRIMARY KEY, tag TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
          location TEXT DEFAULT '', assigned_to TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS tickets(
          id INTEGER PRIMARY KEY, title TEXT NOT NULL, description TEXT DEFAULT '',
          category TEXT NOT NULL, priority TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Open',
          requester TEXT NOT NULL, assignee TEXT DEFAULT '', asset_tag TEXT DEFAULT '',
          created_at TEXT NOT NULL, due_at TEXT NOT NULL, resolved_at TEXT);
        CREATE TABLE IF NOT EXISTS comments(
          id INTEGER PRIMARY KEY, ticket_id INTEGER NOT NULL REFERENCES tickets(id),
          author TEXT NOT NULL, body TEXT NOT NULL, created_at TEXT NOT NULL);
        """
    )
    for username, password, role in [
        ("admin", "admin123", "admin"),
        ("tech", "tech123", "technician"),
        ("user", "user123", "requester"),
    ]:
        conn.execute(
            "INSERT OR IGNORE INTO users(username,password_hash,role) VALUES(?,?,?)",
            (username, generate_password_hash(password), role),
        )
    for tag, name, loc in [
        ("PC-001", "Office Desktop", "Hofuf Office"),
        ("LT-001", "Support Laptop", "IT Room"),
        ("PR-001", "Network Printer", "Reception"),
    ]:
        conn.execute("INSERT OR IGNORE INTO assets(tag,name,location) VALUES(?,?,?)", (tag, name, loc))
    conn.commit()
    conn.close()


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "username" not in session:
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def staff_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if session.get("role") not in ("admin", "technician"):
            return "Staff only", 403
        return view(*args, **kwargs)
    return wrapped


PAGE = """<!doctype html><html><head><meta charset=utf-8>
<meta name=viewport content='width=device-width,initial-scale=1'>
<title>HelpDesk Ticket System</title><style>
body{font-family:system-ui,sans-serif;margin:0;background:#eef3f8;color:#17263a}
header{background:#12365e;color:#fff;padding:16px 20px;display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap}
main{max-width:1050px;margin:auto;padding:18px}.card{background:#fff;border-radius:14px;padding:18px;margin:14px 0;box-shadow:0 2px 10px #0001}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}.num{font-size:32px;font-weight:800;color:#12365e}
input,select,textarea{width:100%;padding:10px;margin:5px 0 12px;border:1px solid #b9c9da;border-radius:8px;box-sizing:border-box}
button,.btn{background:#147d8a;color:#fff;border:0;padding:10px 16px;border-radius:8px;text-decoration:none;display:inline-block;cursor:pointer}
table{width:100%;border-collapse:collapse}td,th{padding:9px;border-bottom:1px solid #dde6ef;text-align:left}
.badge{padding:3px 8px;border-radius:20px;background:#dcebf7}.overdue{color:#b00020;font-weight:700}
a{color:#0b6572}@media(max-width:650px){table{font-size:13px}td,th{padding:6px}}
</style></head><body><header><strong>HelpDesk Ticket System</strong>
<span>{% if session.username %}{{session.username}} ({{session.role}}) · <a style=color:#fff href=/logout>Logout</a>{% endif %}</span></header>
<main>{{body|safe}}</main></body></html>"""


def render(body):
    return render_template_string(PAGE, body=body)


@app.route("/login", methods=["GET", "POST"])
def login():
    error = ""
    if request.method == "POST":
        row = db().execute("SELECT * FROM users WHERE username=?", (request.form["username"],)).fetchone()
        if row and check_password_hash(row["password_hash"], request.form["password"]):
            session["username"] = row["username"]
            session["role"] = row["role"]
            return redirect(url_for("index"))
        error = "<p class=overdue>Wrong username or password.</p>"
    return render(f"""<div class=card><h1>Login</h1>{error}
    <form method=post><label>Username<input name=username required></label>
    <label>Password<input name=password type=password required></label>
    <button>Login</button></form>
    <p>Demo: admin/admin123 · tech/tech123 · user/user123</p></div>""")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
@login_required
def index():
    q = request.args.get("q", "").strip()
    status = request.args.get("status", "")
    sql = "SELECT * FROM tickets WHERE 1=1"
    args = []
    if session["role"] == "requester":
        sql += " AND requester=?"
        args.append(session["username"])
    if q:
        sql += " AND (title LIKE ? OR description LIKE ? OR asset_tag LIKE ?)"
        args += [f"%{q}%"] * 3
    if status in STATUSES:
        sql += " AND status=?"
        args.append(status)
    tickets = db().execute(sql + " ORDER BY id DESC", args).fetchall()
    counts = {s: db().execute("SELECT COUNT(*) c FROM tickets WHERE status=?", (s,)).fetchone()["c"] for s in STATUSES}
    overdue = db().execute(
        "SELECT COUNT(*) c FROM tickets WHERE due_at < ? AND status NOT IN ('Resolved','Closed')",
        (datetime.now().isoformat(timespec="seconds"),),
    ).fetchone()["c"]
    cards = "".join(f"<div class=card><div class=num>{counts[s]}</div>{s}</div>" for s in STATUSES)
    cards += f"<div class=card><div class='num overdue'>{overdue}</div>Overdue</div>"
    rows = ""
    now = datetime.now().isoformat(timespec="seconds")
    for t in tickets:
        cls = "overdue" if t["due_at"] < now and t["status"] not in ("Resolved", "Closed") else ""
        rows += f"""<tr><td><a href=/ticket/{t['id']}>#{t['id']}</a></td><td>{escape(t['title'])}</td>
        <td>{t['category']}</td><td><span class=badge>{t['priority']}</span></td>
        <td>{t['status']}</td><td>{t['assignee'] or '-'}</td><td class={cls}>{t['due_at'][:16].replace('T',' ')}</td></tr>"""
    options = "".join(f"<option {'selected' if status==s else ''}>{s}</option>" for s in [""] + STATUSES)
    return render(f"""<h1>Dashboard</h1><div class=grid>{cards}</div>
    <p><a class=btn href=/new>New Ticket</a> <a class=btn href=/assets>Assets</a></p>
    <div class=card><form><input name=q value="{q}" placeholder='Search title, description, asset tag'>
    <select name=status>{options}</select><button>Filter</button></form>
    <table><tr><th>ID</th><th>Title</th><th>Category</th><th>Priority</th><th>Status</th><th>Assignee</th><th>SLA Due</th></tr>{rows}</table></div>""")


@app.route("/new", methods=["GET", "POST"])
@login_required
def new_ticket():
    if request.method == "POST":
        priority = request.form.get("priority", "Medium")
        if priority not in PRIORITIES:
            priority = "Medium"
        now = datetime.now()
        cur = db().execute(
            """INSERT INTO tickets(title,description,category,priority,requester,asset_tag,created_at,due_at)
               VALUES(?,?,?,?,?,?,?,?)""",
            (
                request.form["title"].strip(),
                request.form.get("description", "").strip(),
                request.form.get("category", "Other"),
                priority,
                session["username"],
                request.form.get("asset_tag", "").strip(),
                now.isoformat(timespec="seconds"),
                (now + timedelta(hours=SLA_HOURS[priority])).isoformat(timespec="seconds"),
            ),
        )
        db().commit()
        return redirect(url_for("ticket", ticket_id=cur.lastrowid))
    cats = "".join(f"<option>{c}</option>" for c in CATEGORIES)
    pris = "".join(f"<option>{p}</option>" for p in PRIORITIES)
    assets = db().execute("SELECT tag,name FROM assets ORDER BY tag").fetchall()
    asset_opts = "<option value=''>No asset</option>" + "".join(
        f"<option value='{a['tag']}'>{a['tag']} - {a['name']}</option>" for a in assets
    )
    return render(f"""<div class=card><h1>New Ticket</h1><form method=post>
    <label>Title<input name=title required></label>
    <label>Description<textarea name=description rows=5></textarea></label>
    <label>Category<select name=category>{cats}</select></label>
    <label>Priority<select name=priority>{pris}</select></label>
    <label>Asset<select name=asset_tag>{asset_opts}</select></label>
    <button>Create Ticket</button></form></div>""")


@app.route("/ticket/<int:ticket_id>", methods=["GET", "POST"])
@login_required
def ticket(ticket_id):
    t = db().execute("SELECT * FROM tickets WHERE id=?", (ticket_id,)).fetchone()
    if not t:
        return "Ticket not found", 404
    if session["role"] == "requester" and t["requester"] != session["username"]:
        return "Not your ticket", 403
    if request.method == "POST":
        if request.form.get("comment"):
            db().execute(
                "INSERT INTO comments(ticket_id,author,body,created_at) VALUES(?,?,?,?)",
                (ticket_id, session["username"], request.form["comment"].strip(),
                 datetime.now().isoformat(timespec="seconds")),
            )
        if session["role"] in ("admin", "technician") and request.form.get("status") in STATUSES:
            status = request.form["status"]
            resolved = datetime.now().isoformat(timespec="seconds") if status in ("Resolved", "Closed") else None
            db().execute(
                "UPDATE tickets SET status=?, assignee=?, resolved_at=? WHERE id=?",
                (status, request.form.get("assignee", "").strip(), resolved, ticket_id),
            )
        db().commit()
        return redirect(url_for("ticket", ticket_id=ticket_id))
    comments = db().execute("SELECT * FROM comments WHERE ticket_id=? ORDER BY id", (ticket_id,)).fetchall()
    comment_html = "".join(
        f"<div class=card><strong>{c['author']}</strong> · {c['created_at'][:16].replace('T',' ')}<p>{escape(c['body'])}</p></div>"
        for c in comments
    )
    staff_form = ""
    if session["role"] in ("admin", "technician"):
        opts = "".join(f"<option {'selected' if t['status']==s else ''}>{s}</option>" for s in STATUSES)
        staff_form = f"""<label>Status<select name=status>{opts}</select></label>
        <label>Assignee<input name=assignee value="{t['assignee']}"></label>"""
    return render(f"""<div class=card><h1>#{t['id']} {escape(t['title'])}</h1>
    <p><span class=badge>{t['status']}</span> <span class=badge>{t['priority']}</span> {t['category']}</p>
    <p>{escape(t['description'])}</p><p>Requester: {t['requester']} · Asset: {t['asset_tag'] or '-'}<br>
    Created: {t['created_at'][:16].replace('T',' ')} · SLA due: {t['due_at'][:16].replace('T',' ')}</p>
    <form method=post>{staff_form}<label>Add comment<textarea name=comment rows=3></textarea></label>
    <button>Save</button></form></div>{comment_html}<p><a href=/>Back to dashboard</a></p>""")


@app.route("/assets", methods=["GET", "POST"])
@login_required
def assets():
    if request.method == "POST" and session["role"] in ("admin", "technician"):
        db().execute(
            "INSERT OR IGNORE INTO assets(tag,name,location,assigned_to) VALUES(?,?,?,?)",
            (request.form["tag"].strip(), request.form["name"].strip(),
             request.form.get("location", "").strip(), request.form.get("assigned_to", "").strip()),
        )
        db().commit()
        return redirect(url_for("assets"))
    rows = "".join(
        f"<tr><td>{escape(a['tag'])}</td><td>{escape(a['name'])}</td><td>{escape(a['location'])}</td><td>{escape(a['assigned_to'])}</td></tr>"
        for a in db().execute("SELECT * FROM assets ORDER BY tag").fetchall()
    )
    form = ""
    if session["role"] in ("admin", "technician"):
        form = """<form method=post><label>Tag<input name=tag required></label>
        <label>Name<input name=name required></label><label>Location<input name=location></label>
        <label>Assigned to<input name=assigned_to></label><button>Add Asset</button></form>"""
    return render(f"""<div class=card><h1>Assets</h1>{form}
    <table><tr><th>Tag</th><th>Name</th><th>Location</th><th>Assigned</th></tr>{rows}</table></div>""")


@app.route("/api/tickets")
@staff_required
def api_tickets():
    rows = db().execute("SELECT * FROM tickets ORDER BY id DESC").fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/api/stats")
@staff_required
def api_stats():
    return jsonify({
        "total": db().execute("SELECT COUNT(*) c FROM tickets").fetchone()["c"],
        "open": db().execute(
            "SELECT COUNT(*) c FROM tickets WHERE status NOT IN ('Resolved','Closed')"
        ).fetchone()["c"],
        "assets": db().execute("SELECT COUNT(*) c FROM assets").fetchone()["c"],
    })


init_db()

if __name__ == "__main__":
    print("HelpDesk running at http://127.0.0.1:5002")
    app.run(host="127.0.0.1", port=5002)
