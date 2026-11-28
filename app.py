import os, secrets, sqlite3
from datetime import datetime
from functools import wraps
from pathlib import Path

import qrcode
from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify, abort
from werkzeug.security import generate_password_hash, check_password_hash

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "filazero.db"

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "troque-esta-chave-antes-de-publicar")
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS establishments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            establishment_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('admin','manager','attendant')),
            active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            FOREIGN KEY(establishment_id) REFERENCES establishments(id)
        );
        CREATE TABLE IF NOT EXISTS queues (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            establishment_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            description TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','paused','closed')),
            created_at TEXT NOT NULL,
            FOREIGN KEY(establishment_id) REFERENCES establishments(id)
        );
        CREATE TABLE IF NOT EXISTS attendances (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            queue_id INTEGER NOT NULL,
            protocol TEXT NOT NULL UNIQUE,
            customer_name TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'waiting'
              CHECK(status IN ('waiting','called','completed','no_show','cancelled')),
            priority INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            called_at TEXT,
            finished_at TEXT,
            FOREIGN KEY(queue_id) REFERENCES queues(id)
        );
        CREATE TABLE IF NOT EXISTS audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            action TEXT NOT NULL,
            details TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
        );
        """)
        if not con.execute("SELECT id FROM establishments LIMIT 1").fetchone():
            now = datetime.now().isoformat(timespec="seconds")
            cur = con.execute("INSERT INTO establishments(name,created_at) VALUES(?,?)",
                              ("Estabelecimento demonstração", now))
            eid = cur.lastrowid
            con.execute("""INSERT INTO users(establishment_id,name,email,password_hash,role,created_at)
                           VALUES(?,?,?,?,?,?)""",
                        (eid, "Administrador", "admin@filazero.com",
                         generate_password_hash("FilaZero@123"), "admin", now))
            con.execute("""INSERT INTO queues(establishment_id,name,description,status,created_at)
                           VALUES(?,?,?,?,?)""",
                        (eid, "Atendimento geral", "Fila de demonstração", "active", now))

def log_action(action, details):
    with db() as con:
        con.execute("INSERT INTO audit_logs(user_id,action,details,created_at) VALUES(?,?,?,?)",
                    (session.get("user_id"), action, details, datetime.now().isoformat(timespec="seconds")))

def current_user():
    if not session.get("user_id"):
        return None
    with db() as con:
        return con.execute("SELECT * FROM users WHERE id=? AND active=1", (session["user_id"],)).fetchone()

def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_user():
            return redirect(url_for("login", next=request.path))
        return fn(*args, **kwargs)
    return wrapper

def roles_required(*roles):
    def deco(fn):
        @wraps(fn)
        @login_required
        def wrapper(*args, **kwargs):
            user = current_user()
            if user["role"] not in roles:
                abort(403)
            return fn(*args, **kwargs)
        return wrapper
    return deco

def queue_position(con, attendance):
    row = con.execute("""
      SELECT COUNT(*) AS n FROM attendances
      WHERE queue_id=? AND status='waiting'
        AND (priority > ? OR (priority = ? AND id < ?))
    """, (attendance["queue_id"], attendance["priority"], attendance["priority"], attendance["id"])).fetchone()
    return row["n"] + 1 if attendance["status"] == "waiting" else 0

@app.context_processor
def inject_user():
    return {"logged_user": current_user()}

@app.route("/")
def index():
    with db() as con:
        queues = con.execute("""SELECT q.*, e.name AS establishment_name,
          (SELECT COUNT(*) FROM attendances a WHERE a.queue_id=q.id AND a.status='waiting') AS waiting_count
          FROM queues q JOIN establishments e ON e.id=q.establishment_id
          WHERE q.status='active' ORDER BY q.id""").fetchall()
    return render_template("index.html", queues=queues)

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email","").strip().lower()
        password = request.form.get("password","")
        with db() as con:
            user = con.execute("SELECT * FROM users WHERE email=? AND active=1", (email,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            log_action("login", f"Login realizado por {email}")
            return redirect(request.args.get("next") or url_for("admin"))
        flash("E-mail ou senha inválidos.", "error")
    return render_template("login.html")

@app.route("/logout", methods=["POST"])
@login_required
def logout():
    session.clear()
    return redirect(url_for("index"))

@app.route("/join/<int:queue_id>", methods=["GET","POST"])
def join_queue(queue_id):
    with db() as con:
        queue = con.execute("""SELECT q.*, e.name AS establishment_name FROM queues q
          JOIN establishments e ON e.id=q.establishment_id WHERE q.id=? AND q.status='active'""",
          (queue_id,)).fetchone()
        if not queue:
            abort(404)
        if request.method == "POST":
            name = request.form.get("customer_name","").strip()[:80]
            if not name:
                flash("Informe seu nome para continuar.", "error")
            else:
                protocol = "FZ-" + secrets.token_hex(3).upper()
                con.execute("""INSERT INTO attendances(queue_id,protocol,customer_name,status,created_at)
                  VALUES(?,?,?,'waiting',?)""",
                  (queue_id, protocol, name, datetime.now().isoformat(timespec="seconds")))
                attendance = con.execute("SELECT * FROM attendances WHERE protocol=?", (protocol,)).fetchone()
                position = queue_position(con, attendance)
                return redirect(url_for("ticket", protocol=protocol))
    return render_template("join.html", queue=queue)

@app.route("/ticket/<protocol>")
def ticket(protocol):
    with db() as con:
        attendance = con.execute("""SELECT a.*,q.name AS queue_name,e.name AS establishment_name
          FROM attendances a JOIN queues q ON q.id=a.queue_id
          JOIN establishments e ON e.id=q.establishment_id WHERE a.protocol=?""",
          (protocol,)).fetchone()
        if not attendance:
            abort(404)
        position = queue_position(con, attendance)
    return render_template("ticket.html", attendance=attendance, position=position)

@app.route("/api/ticket/<protocol>")
def ticket_api(protocol):
    with db() as con:
        attendance = con.execute("SELECT * FROM attendances WHERE protocol=?", (protocol,)).fetchone()
        if not attendance:
            return jsonify({"error":"not_found"}), 404
        position = queue_position(con, attendance)
        ahead = max(position - 1, 0) if attendance["status"] == "waiting" else 0
        return jsonify({"protocol":attendance["protocol"],"status":attendance["status"],
                        "position":position,"people_ahead":ahead})

@app.route("/admin")
@roles_required("admin","manager","attendant")
def admin():
    user = current_user()
    with db() as con:
        queues = con.execute("""SELECT q.*,
          (SELECT COUNT(*) FROM attendances a WHERE a.queue_id=q.id AND a.status='waiting') AS waiting_count,
          (SELECT COUNT(*) FROM attendances a WHERE a.queue_id=q.id AND a.status='called') AS called_count
          FROM queues q WHERE q.establishment_id=? ORDER BY q.id DESC""",
          (user["establishment_id"],)).fetchall()
        total_today = con.execute("""SELECT COUNT(*) AS n FROM attendances a JOIN queues q ON q.id=a.queue_id
          WHERE q.establishment_id=? AND date(a.created_at)=date('now','localtime')""",
          (user["establishment_id"],)).fetchone()["n"]
        completed = con.execute("""SELECT COUNT(*) AS n FROM attendances a JOIN queues q ON q.id=a.queue_id
          WHERE q.establishment_id=? AND a.status='completed' AND date(a.finished_at)=date('now','localtime')""",
          (user["establishment_id"],)).fetchone()["n"]
    return render_template("admin.html", queues=queues, total_today=total_today, completed=completed)

@app.route("/admin/queues/create", methods=["POST"])
@roles_required("admin","manager")
def create_queue():
    name = request.form.get("name","").strip()[:80]
    description = request.form.get("description","").strip()[:200]
    if not name:
        flash("Informe o nome da fila.", "error")
        return redirect(url_for("admin"))
    user = current_user()
    with db() as con:
        cur = con.execute("""INSERT INTO queues(establishment_id,name,description,status,created_at)
          VALUES(?,?,?,'active',?)""",
          (user["establishment_id"],name,description,datetime.now().isoformat(timespec="seconds")))
        queue_id = cur.lastrowid
    log_action("queue_created", f"Fila {queue_id}: {name}")
    flash("Fila criada com sucesso.", "success")
    return redirect(url_for("queue_detail", queue_id=queue_id))

@app.route("/admin/queues/<int:queue_id>")
@roles_required("admin","manager","attendant")
def queue_detail(queue_id):
    user = current_user()
    with db() as con:
        queue = con.execute("SELECT * FROM queues WHERE id=? AND establishment_id=?",
                            (queue_id,user["establishment_id"])).fetchone()
        if not queue:
            abort(404)
        attendances = con.execute("""SELECT * FROM attendances WHERE queue_id=?
          ORDER BY CASE status WHEN 'called' THEN 0 WHEN 'waiting' THEN 1 ELSE 2 END,
          priority DESC, id ASC LIMIT 150""", (queue_id,)).fetchall()
        items = []
        for a in attendances:
            items.append({"row":a, "position":queue_position(con,a)})
        waiting_count = con.execute("SELECT COUNT(*) n FROM attendances WHERE queue_id=? AND status='waiting'",
                                    (queue_id,)).fetchone()["n"]
    return render_template("queue_detail.html", queue=queue, items=items, waiting_count=waiting_count)

@app.route("/admin/queues/<int:queue_id>/next", methods=["POST"])
@roles_required("admin","manager","attendant")
def call_next(queue_id):
    user = current_user()
    with db() as con:
        queue = con.execute("SELECT * FROM queues WHERE id=? AND establishment_id=?",
                            (queue_id,user["establishment_id"])).fetchone()
        if not queue:
            abort(404)
        nxt = con.execute("""SELECT * FROM attendances WHERE queue_id=? AND status='waiting'
          ORDER BY priority DESC,id ASC LIMIT 1""", (queue_id,)).fetchone()
        if nxt:
            con.execute("UPDATE attendances SET status='called',called_at=? WHERE id=?",
                        (datetime.now().isoformat(timespec="seconds"),nxt["id"]))
    if nxt:
        log_action("attendance_called", f"Chamado protocolo {nxt['protocol']}")
        flash(f"Protocolo {nxt['protocol']} chamado.", "success")
    else:
        flash("Não há pessoas aguardando nesta fila.", "error")
    return redirect(url_for("queue_detail", queue_id=queue_id))

@app.route("/admin/attendance/<int:attendance_id>/status", methods=["POST"])
@roles_required("admin","manager","attendant")
def update_status(attendance_id):
    status = request.form.get("status")
    allowed = {"completed","no_show","cancelled","waiting"}
    if status not in allowed:
        abort(400)
    user = current_user()
    with db() as con:
        row = con.execute("""SELECT a.* FROM attendances a JOIN queues q ON q.id=a.queue_id
          WHERE a.id=? AND q.establishment_id=?""", (attendance_id,user["establishment_id"])).fetchone()
        if not row:
            abort(404)
        finished = datetime.now().isoformat(timespec="seconds") if status in {"completed","no_show","cancelled"} else None
        con.execute("UPDATE attendances SET status=?,finished_at=? WHERE id=?",
                    (status,finished,attendance_id))
    log_action("attendance_status", f"{row['protocol']} atualizado para {status}")
    flash("Status atualizado.", "success")
    return redirect(url_for("queue_detail", queue_id=row["queue_id"]))

@app.route("/admin/queues/<int:queue_id>/status", methods=["POST"])
@roles_required("admin","manager")
def update_queue_status(queue_id):
    status = request.form.get("status")
    if status not in {"active","paused","closed"}:
        abort(400)
    user = current_user()
    with db() as con:
        cur = con.execute("UPDATE queues SET status=? WHERE id=? AND establishment_id=?",
                          (status,queue_id,user["establishment_id"]))
        if cur.rowcount == 0:
            abort(404)
    log_action("queue_status", f"Fila {queue_id} atualizada para {status}")
    return redirect(url_for("admin"))

@app.route("/admin/queues/<int:queue_id>/qr")
@roles_required("admin","manager","attendant")
def queue_qr(queue_id):
    user = current_user()
    with db() as con:
        queue = con.execute("SELECT * FROM queues WHERE id=? AND establishment_id=?",
                            (queue_id,user["establishment_id"])).fetchone()
    if not queue:
        abort(404)
    join_url = request.url_root.rstrip("/") + url_for("join_queue", queue_id=queue_id)
    img = qrcode.make(join_url)
    filename = f"queue_{queue_id}.png"
    img.save(BASE_DIR / "static" / "qrcodes" / filename)
    return render_template("qr.html", queue=queue, filename=filename, join_url=join_url)

@app.route("/health")
def health():
    return jsonify({"status":"ok","service":"FilaZero"})

@app.errorhandler(403)
def forbidden(_):
    return render_template("error.html", code=403, message="Você não tem permissão para acessar esta área."), 403

@app.errorhandler(404)
def not_found(_):
    return render_template("error.html", code=404, message="A página ou registro solicitado não foi encontrado."), 404

init_db()

if __name__ == "__main__":
    app.run(
        debug=os.environ.get("FLASK_DEBUG") == "1",
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000))
    )
