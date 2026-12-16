#!/usr/bin/env python3
"""SIPROYEK — Manajemen Proyek & Tugas. Python 3.12 stdlib + SQLite."""
import csv, hashlib, hmac, io, json, os, re, secrets, sqlite3
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

BASE = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("SIPROYEK_DB", BASE / "siproyek.db"))
SESSIONS = {}
ROLES_WRITE = {"admin", "manajer", "anggota"}
PROJECT_STATUSES = ("PERENCANAAN", "AKTIF", "PAUSE", "SELESAI", "BATAL")
PRIORITIES = ("RENDAH", "SEDANG", "TINGGI", "KRITIS")
# Alur tugas: maju selangkah, atau REVIEW kembali ke BERJALAN (revisi)
TASK_FLOW = {"BACKLOG": ("BERJALAN",), "BERJALAN": ("REVIEW",),
             "REVIEW": ("SELESAI", "BERJALAN"), "SELESAI": ()}

def hash_password(pw, salt=None):
    salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), 200_000)
    return f"{salt}${dk.hex()}"

def verify_password(pw, stored):
    try:
        salt, _ = stored.split("$", 1)
        return hmac.compare_digest(hash_password(pw, salt), stored)
    except Exception:
        return False

def connect(db_path=None):
    conn = sqlite3.connect(db_path or DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn

def init_db(db_path=None):
    conn = connect(db_path)
    conn.executescript((BASE / "schema.sql").read_text(encoding="utf-8"))
    conn.commit(); return conn

def audit(conn, user_id, action, entity, entity_id=None, detail=""):
    conn.execute("INSERT INTO audit_log(user_id,action,entity,entity_id,detail) VALUES(?,?,?,?,?)",
                 (user_id, action, entity, entity_id, detail))

def _date(value, label):
    try:
        return date.fromisoformat(str(value)).isoformat()
    except (TypeError, ValueError):
        raise ValueError(f"{label} harus tanggal YYYY-MM-DD yang valid")

def _project(conn, project_id):
    r = conn.execute("SELECT id,code,name,client_name,manager_id,status,start_date,due_date,"
                     "budget,hourly_rate FROM projects WHERE id=?", (project_id,)).fetchone()
    if not r: raise ValueError("Proyek tidak ditemukan")
    return r

def _task(conn, task_id):
    r = conn.execute("SELECT id,project_id,milestone_id,title,assignee_id,priority,status,"
                     "estimate_hours,due_date FROM tasks WHERE id=?", (task_id,)).fetchone()
    if not r: raise ValueError("Tugas tidak ditemukan")
    return r

def is_member(conn, project_id, user_id):
    p = conn.execute("SELECT manager_id FROM projects WHERE id=?", (project_id,)).fetchone()
    if p and p["manager_id"] == user_id: return True
    return bool(conn.execute("SELECT 1 FROM project_members WHERE project_id=? AND user_id=?",
                             (project_id, user_id)).fetchone())

def create_project(conn, data, user_id=None):
    name = str(data.get("name", "")).strip()
    if not name: raise ValueError("Nama proyek wajib diisi")
    manager_id = int(data["manager_id"])
    mgr = conn.execute("SELECT id,role FROM users WHERE id=? AND is_active=1", (manager_id,)).fetchone()
    if not mgr: raise ValueError("Manajer proyek tidak ditemukan")
    if mgr["role"] not in ("admin", "manajer"):
        raise ValueError("Manajer proyek harus berperan admin/manajer")
    start = _date(data.get("start_date"), "Tanggal mulai")
    due = _date(data.get("due_date"), "Tenggat proyek")
    if due < start: raise ValueError("Tenggat proyek tidak boleh sebelum tanggal mulai")
    budget, rate = int(data.get("budget") or 0), int(data.get("hourly_rate") or 0)
    if budget < 0 or rate < 0: raise ValueError("Anggaran dan tarif per jam tidak boleh negatif")
    code = str(data.get("code", "")).strip().upper() or "PRJ-" + secrets.token_hex(3).upper()
    if conn.execute("SELECT id FROM projects WHERE code=?", (code,)).fetchone():
        raise ValueError("Kode proyek sudah dipakai")
    cur = conn.execute(
        "INSERT INTO projects(code,name,client_name,manager_id,start_date,due_date,budget,"
        "hourly_rate,description) VALUES(?,?,?,?,?,?,?,?,?)",
        (code, name, str(data.get("client_name", "")), manager_id, start, due, budget, rate,
         str(data.get("description", ""))))
    conn.execute("INSERT OR IGNORE INTO project_members(project_id,user_id,role_in_project)"
                 " VALUES(?,?,'Manajer Proyek')", (cur.lastrowid, manager_id))
    audit(conn, user_id, "CREATE", "projects", cur.lastrowid, f"{code} {name}")
    conn.commit(); return cur.lastrowid

def add_member(conn, project_id, user_id_member, role_in_project="Anggota", user_id=None):
    p = _project(conn, project_id)
    if p["status"] in ("SELESAI", "BATAL"):
        raise ValueError(f"Proyek {p['status']} tidak bisa ditambah anggota")
    u = conn.execute("SELECT id,full_name FROM users WHERE id=? AND is_active=1",
                     (int(user_id_member),)).fetchone()
    if not u: raise ValueError("Pengguna tidak ditemukan")
    if is_member(conn, project_id, u["id"]):
        raise ValueError(f"{u['full_name']} sudah anggota proyek ini")
    conn.execute("INSERT INTO project_members(project_id,user_id,role_in_project) VALUES(?,?,?)",
                 (project_id, u["id"], str(role_in_project or "Anggota")))
    audit(conn, user_id, "ADD_MEMBER", "projects", project_id, u["full_name"]); conn.commit()

def set_project_status(conn, project_id, status, user_id=None):
    p = _project(conn, project_id)
    status = str(status).upper()
    if status not in PROJECT_STATUSES: raise ValueError("Status proyek tidak valid")
    if p["status"] in ("SELESAI", "BATAL"):
        raise ValueError(f"Proyek {p['status']} bersifat final")
    if status == "SELESAI":
        open_tasks = conn.execute(
            "SELECT COUNT(*) n FROM tasks WHERE project_id=? AND status<>'SELESAI'",
            (project_id,)).fetchone()["n"]
        if open_tasks:
            raise ValueError(f"Masih ada {open_tasks} tugas belum selesai; proyek belum bisa ditutup")
        conn.execute("UPDATE projects SET status='SELESAI',"
                     "completed_at=datetime('now','localtime') WHERE id=?", (project_id,))
    else:
        conn.execute("UPDATE projects SET status=? WHERE id=?", (status, project_id))
    audit(conn, user_id, "STATUS_" + status, "projects", project_id, p["code"]); conn.commit()
    return {"status": status}

def create_milestone(conn, data, user_id=None):
    p = _project(conn, int(data["project_id"]))
    if p["status"] in ("SELESAI", "BATAL"):
        raise ValueError(f"Proyek {p['status']} tidak bisa ditambah milestone")
    title = str(data.get("title", "")).strip()
    if not title: raise ValueError("Judul milestone wajib diisi")
    due = _date(data.get("due_date"), "Tenggat milestone")
    if due > p["due_date"]:
        raise ValueError("Tenggat milestone tidak boleh melewati tenggat proyek")
    cur = conn.execute("INSERT INTO milestones(project_id,title,due_date) VALUES(?,?,?)",
                       (p["id"], title, due))
    audit(conn, user_id, "CREATE", "milestones", cur.lastrowid, title); conn.commit()
    return cur.lastrowid

def complete_milestone(conn, milestone_id, user_id=None):
    m = conn.execute("SELECT id,project_id,title,status FROM milestones WHERE id=?",
                     (milestone_id,)).fetchone()
    if not m: raise ValueError("Milestone tidak ditemukan")
    if m["status"] == "SELESAI": raise ValueError("Milestone sudah selesai")
    open_tasks = conn.execute(
        "SELECT COUNT(*) n FROM tasks WHERE milestone_id=? AND status<>'SELESAI'",
        (milestone_id,)).fetchone()["n"]
    if open_tasks:
        raise ValueError(f"Masih ada {open_tasks} tugas milestone ini yang belum selesai")
    conn.execute("UPDATE milestones SET status='SELESAI' WHERE id=?", (milestone_id,))
    audit(conn, user_id, "COMPLETE", "milestones", milestone_id, m["title"]); conn.commit()

def create_task(conn, data, user_id=None):
    p = _project(conn, int(data["project_id"]))
    if p["status"] in ("SELESAI", "BATAL"):
        raise ValueError(f"Proyek {p['status']} tidak bisa ditambah tugas")
    title = str(data.get("title", "")).strip()
    if not title: raise ValueError("Judul tugas wajib diisi")
    priority = str(data.get("priority") or "SEDANG").upper()
    if priority not in PRIORITIES: raise ValueError("Prioritas tidak valid")
    estimate = float(data.get("estimate_hours") or 0)
    if estimate < 0: raise ValueError("Estimasi jam tidak boleh negatif")
    assignee_id = data.get("assignee_id")
    if assignee_id:
        assignee_id = int(assignee_id)
        if not is_member(conn, p["id"], assignee_id):
            raise ValueError("Penanggung jawab harus anggota proyek (tambahkan sebagai anggota dulu)")
    milestone_id = data.get("milestone_id")
    if milestone_id:
        milestone_id = int(milestone_id)
        m = conn.execute("SELECT id,project_id FROM milestones WHERE id=?", (milestone_id,)).fetchone()
        if not m or m["project_id"] != p["id"]:
            raise ValueError("Milestone bukan milik proyek ini")
    due = None
    if data.get("due_date"):
        due = _date(data["due_date"], "Tenggat tugas")
        if due > p["due_date"]:
            raise ValueError("Tenggat tugas tidak boleh melewati tenggat proyek")
    cur = conn.execute(
        "INSERT INTO tasks(project_id,milestone_id,title,description,assignee_id,priority,"
        "estimate_hours,due_date) VALUES(?,?,?,?,?,?,?,?)",
        (p["id"], milestone_id, title, str(data.get("description", "")), assignee_id,
         priority, estimate, due))
    audit(conn, user_id, "CREATE", "tasks", cur.lastrowid, title); conn.commit()
    return cur.lastrowid

def add_dependency(conn, task_id, depends_on_id, user_id=None):
    t, dep = _task(conn, int(task_id)), _task(conn, int(depends_on_id))
    if t["id"] == dep["id"]: raise ValueError("Tugas tidak bisa bergantung pada dirinya sendiri")
    if t["project_id"] != dep["project_id"]:
        raise ValueError("Dependensi hanya antar tugas dalam proyek yang sama")
    # Tolak siklus: dep tidak boleh (langsung/transitif) bergantung pada t
    seen, stack = set(), [dep["id"]]
    while stack:
        cur = stack.pop()
        if cur == t["id"]: raise ValueError("Dependensi ini membentuk siklus")
        if cur in seen: continue
        seen.add(cur)
        stack += [r["depends_on_id"] for r in conn.execute(
            "SELECT depends_on_id FROM task_dependencies WHERE task_id=?", (cur,))]
    if conn.execute("SELECT 1 FROM task_dependencies WHERE task_id=? AND depends_on_id=?",
                    (t["id"], dep["id"])).fetchone():
        raise ValueError("Dependensi sudah ada")
    conn.execute("INSERT INTO task_dependencies(task_id,depends_on_id) VALUES(?,?)",
                 (t["id"], dep["id"]))
    audit(conn, user_id, "ADD_DEPENDENCY", "tasks", t["id"], f"menunggu tugas {dep['id']}")
    conn.commit()

def set_task_status(conn, task_id, status, actor=None):
    """actor: dict user (untuk RBAC anggota); None = sistem/seed."""
    t = _task(conn, task_id)
    status = str(status).upper()
    if status not in TASK_FLOW: raise ValueError("Status tugas tidak valid")
    if status not in TASK_FLOW[t["status"]]:
        raise ValueError(f"Tugas {t['status']} tidak bisa langsung ke {status}")
    if actor and actor["role"] == "anggota" and t["assignee_id"] != actor["id"]:
        raise ValueError("Anggota hanya bisa mengubah status tugasnya sendiri")
    if status == "SELESAI":
        blockers = conn.execute(
            "SELECT t.title FROM task_dependencies d JOIN tasks t ON t.id=d.depends_on_id"
            " WHERE d.task_id=? AND t.status<>'SELESAI' LIMIT 5", (task_id,)).fetchall()
        if blockers:
            raise ValueError("Tugas terhalang dependensi belum selesai: "
                             + ", ".join(b["title"] for b in blockers))
        conn.execute("UPDATE tasks SET status='SELESAI',"
                     "completed_at=datetime('now','localtime') WHERE id=?", (task_id,))
    else:
        conn.execute("UPDATE tasks SET status=? WHERE id=?", (status, task_id))
    audit(conn, actor["id"] if actor else None, "STATUS_" + status, "tasks", task_id, t["title"])
    conn.commit(); return {"status": status}

def assign_task(conn, task_id, assignee_id, user_id=None):
    t = _task(conn, task_id)
    if t["status"] == "SELESAI": raise ValueError("Tugas selesai tidak bisa dialihkan")
    if assignee_id is not None and not is_member(conn, t["project_id"], int(assignee_id)):
        raise ValueError("Penanggung jawab harus anggota proyek")
    conn.execute("UPDATE tasks SET assignee_id=? WHERE id=?",
                 (None if assignee_id is None else int(assignee_id), task_id))
    audit(conn, user_id, "ASSIGN", "tasks", task_id, str(assignee_id)); conn.commit()

def log_time(conn, task_id, data, actor=None):
    t = _task(conn, task_id)
    p = _project(conn, t["project_id"])
    if p["status"] in ("SELESAI", "BATAL"):
        raise ValueError(f"Proyek {p['status']} tidak menerima catatan jam kerja")
    hours = float(data["hours"])
    if not 0 < hours <= 24: raise ValueError("Jam kerja harus > 0 dan maksimal 24 per catatan")
    user_id = int(data.get("user_id") or (actor["id"] if actor else 0))
    if not user_id or not is_member(conn, t["project_id"], user_id):
        raise ValueError("Pencatat jam harus anggota proyek")
    if actor and actor["role"] == "anggota" and user_id != actor["id"]:
        raise ValueError("Anggota hanya bisa mencatat jam kerjanya sendiri")
    logged = _date(data.get("logged_date") or date.today().isoformat(), "Tanggal kerja")
    if logged > date.today().isoformat():
        raise ValueError("Tanggal kerja tidak boleh di masa depan")
    cur = conn.execute("INSERT INTO time_logs(task_id,user_id,hours,note,logged_date)"
                       " VALUES(?,?,?,?,?)",
                       (task_id, user_id, hours, str(data.get("note", "")), logged))
    audit(conn, actor["id"] if actor else user_id, "LOG_TIME", "tasks", task_id, f"{hours} jam")
    conn.commit(); return cur.lastrowid

def add_comment(conn, task_id, body, actor):
    t = _task(conn, task_id)
    body = str(body or "").strip()
    if not body: raise ValueError("Komentar tidak boleh kosong")
    if actor["role"] == "anggota" and not is_member(conn, t["project_id"], actor["id"]):
        raise ValueError("Hanya anggota proyek yang bisa berkomentar")
    cur = conn.execute("INSERT INTO comments(task_id,user_id,body) VALUES(?,?,?)",
                       (task_id, actor["id"], body))
    audit(conn, actor["id"], "COMMENT", "tasks", task_id, body[:80]); conn.commit()
    return cur.lastrowid

def project_progress(conn, project_id):
    row = conn.execute(
        "SELECT COUNT(*) total, COALESCE(SUM(status='SELESAI'),0) done,"
        " COALESCE(SUM(estimate_hours),0) est_total,"
        " COALESCE(SUM(CASE WHEN status='SELESAI' THEN estimate_hours ELSE 0 END),0) est_done"
        " FROM tasks WHERE project_id=?", (project_id,)).fetchone()
    logged = conn.execute(
        "SELECT COALESCE(SUM(l.hours),0) n FROM time_logs l JOIN tasks t ON t.id=l.task_id"
        " WHERE t.project_id=?", (project_id,)).fetchone()["n"]
    return {"total_tugas": row["total"], "tugas_selesai": row["done"],
            "progres_persen": round(100 * row["done"] / row["total"], 1) if row["total"] else 0,
            "progres_estimasi_persen": round(100 * row["est_done"] / row["est_total"], 1)
                                       if row["est_total"] else None,
            "jam_tercatat": logged}

def dashboard(conn, today=None):
    t = today or date.today().isoformat()
    week_ago = (date.fromisoformat(t) - timedelta(days=6)).isoformat()
    soon = (date.fromisoformat(t) + timedelta(days=7)).isoformat()
    one = lambda sql, p=(): conn.execute(sql, p).fetchone()["n"]
    return {
        "tanggal": t,
        "proyek_aktif": one("SELECT COUNT(*) n FROM projects WHERE status='AKTIF'"),
        "proyek_total": one("SELECT COUNT(*) n FROM projects WHERE status<>'BATAL'"),
        "tugas_terbuka": one("SELECT COUNT(*) n FROM tasks WHERE status<>'SELESAI'"),
        "tugas_selesai": one("SELECT COUNT(*) n FROM tasks WHERE status='SELESAI'"),
        "tugas_terlambat": one("SELECT COUNT(*) n FROM tasks WHERE status<>'SELESAI'"
                               " AND due_date IS NOT NULL AND due_date<?", (t,)),
        "tugas_kritis_terbuka": one("SELECT COUNT(*) n FROM tasks WHERE status<>'SELESAI'"
                                    " AND priority='KRITIS'"),
        "jam_7_hari": one("SELECT COALESCE(SUM(hours),0) n FROM time_logs"
                          " WHERE logged_date BETWEEN ? AND ?", (week_ago, t)),
        "proyek_berisiko": [dict(r) for r in conn.execute(
            "SELECT p.code,p.name,p.due_date,COUNT(t.id) total_tugas,"
            " COALESCE(SUM(t.status='SELESAI'),0) tugas_selesai FROM projects p"
            " LEFT JOIN tasks t ON t.project_id=p.id"
            " WHERE p.status IN ('PERENCANAAN','AKTIF','PAUSE') AND p.due_date<=?"
            " GROUP BY p.id ORDER BY p.due_date LIMIT 10", (soon,))],
        "tugas_terlambat_list": [dict(r) for r in conn.execute(
            "SELECT t.id,t.title,t.priority,t.due_date,p.code AS project_code,"
            " u.full_name AS assignee_name FROM tasks t JOIN projects p ON p.id=t.project_id"
            " LEFT JOIN users u ON u.id=t.assignee_id"
            " WHERE t.status<>'SELESAI' AND t.due_date IS NOT NULL AND t.due_date<?"
            " ORDER BY t.due_date LIMIT 10", (t,))],
        "beban_anggota": [dict(r) for r in conn.execute(
            "SELECT u.full_name,COUNT(t.id) tugas_terbuka,"
            " COALESCE(SUM(t.estimate_hours),0) estimasi_jam FROM users u"
            " JOIN tasks t ON t.assignee_id=u.id AND t.status<>'SELESAI'"
            " GROUP BY u.id ORDER BY tugas_terbuka DESC LIMIT 10")],
        "status_tugas": [dict(r) for r in conn.execute(
            "SELECT status,COUNT(*) n FROM tasks GROUP BY status ORDER BY status LIMIT 10")],
        "anggaran": [dict(r) for r in conn.execute(
            "SELECT p.code,p.name,p.budget,p.hourly_rate,"
            " COALESCE(SUM(l.hours),0) jam_tercatat,"
            " COALESCE(SUM(l.hours),0)*p.hourly_rate AS biaya_tercatat"
            " FROM projects p LEFT JOIN tasks t ON t.project_id=p.id"
            " LEFT JOIN time_logs l ON l.task_id=t.id"
            " WHERE p.status<>'BATAL' GROUP BY p.id ORDER BY p.due_date LIMIT 20")],
    }

HTML = r"""<!doctype html><html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SIPROYEK — Manajemen Proyek &amp; Tugas</title>
<style>
:root{--bg:#f4f6f8;--card:#fff;--ink:#17202a;--mut:#5d6d7e;--acc:#1d4ed8;--line:#dbe2ea;--bad:#b42318;--ok:#067647}
*{box-sizing:border-box}body{margin:0;font-family:system-ui,Segoe UI,Arial,sans-serif;background:var(--bg);color:var(--ink)}
header{background:#1e3a5f;color:#fff;padding:14px 20px;display:flex;justify-content:space-between;align-items:center}
main{max-width:1180px;margin:20px auto;padding:0 16px 40px}.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px;margin:14px 0}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px}.kpi b{font-size:26px;display:block}.kpi span{color:var(--mut);font-size:13px}
table{width:100%;border-collapse:collapse;font-size:14px}th,td{border-bottom:1px solid var(--line);padding:8px;text-align:left;vertical-align:top}th{color:var(--mut)}
input,select{padding:9px;border:1px solid var(--line);border-radius:7px;margin:4px 4px 4px 0;font:inherit}
button{background:var(--acc);color:#fff;border:0;border-radius:7px;padding:8px 13px;cursor:pointer;font:inherit}
button.ghost{background:#e8eef7;color:var(--ink)}.err{color:var(--bad)}.mut{color:var(--mut)}.row{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
.badge{display:inline-block;padding:2px 8px;border-radius:99px;background:#e8eef7;font-size:12px}
.badge.kritis{background:#fde8e5;color:var(--bad)}.badge.telat{background:#fde8e5;color:var(--bad)}
.bar{height:10px;background:#e8eef7;border-radius:99px;min-width:110px}.bar i{display:block;height:100%;background:var(--ok);border-radius:99px}
:focus-visible{outline:3px solid #93c5fd;outline-offset:2px}@media(max-width:640px){table{font-size:12px}}
</style></head><body>
<header><strong>SIPROYEK — Studio Digital Nusantara, Sukabumi</strong><span id="who"></span></header>
<main>
<section class="card" id="loginBox"><h2>Masuk</h2>
<p class="mut">Demo: admin/admin123 · manajer/manajer123 · anggota/anggota123 · viewer/viewer123</p>
<div class="row"><input id="u" placeholder="Username" autocomplete="username"><input id="p" type="password" placeholder="Password" autocomplete="current-password">
<button onclick="login()">Masuk</button></div><p class="err" id="loginErr" role="alert"></p></section>
<div id="app" hidden>
<section class="grid" id="kpis" aria-live="polite"></section>
<section class="card"><h2>Proyek</h2><div class="row"><button class="ghost" onclick="loadAll()">Muat ulang</button>
<a href="/api/export/projects.csv"><button class="ghost" type="button">Ekspor CSV proyek</button></a>
<a href="/api/export/tasks.csv"><button class="ghost" type="button">Ekspor CSV tugas</button></a></div>
<table><thead><tr><th>Kode</th><th>Proyek / Klien</th><th>Manajer</th><th>Tenggat</th><th>Progres tugas</th><th>Jam tercatat</th><th>Anggaran terpakai</th><th>Status</th></tr></thead>
<tbody id="projects"></tbody></table><p class="mut" id="projectsEmpty"></p>
<h3>Proyek baru (admin/manajer)</h3>
<div class="row"><input id="prName" placeholder="Nama proyek" style="min-width:240px"><input id="prClient" placeholder="Klien">
<input id="prStart" type="date" aria-label="Tanggal mulai"><input id="prDue" type="date" aria-label="Tenggat">
<input id="prBudget" type="number" min="0" placeholder="Anggaran (Rp)" style="width:160px">
<input id="prRate" type="number" min="0" placeholder="Tarif/jam (Rp)" style="width:150px">
<button onclick="submitProject()">Buat proyek</button></div></section>
<section class="card" id="tasksCard"><h2>Papan Tugas</h2>
<div class="row"><label>Filter status <select id="fStatus" onchange="loadTasks()">
<option value="">Semua</option><option>BACKLOG</option><option>BERJALAN</option><option>REVIEW</option><option>SELESAI</option></select></label></div>
<table><thead><tr><th>Tugas</th><th>Proyek</th><th>Penanggung jawab</th><th>Prioritas</th><th>Tenggat</th><th>Estimasi / tercatat</th><th>Status</th><th>Aksi</th></tr></thead>
<tbody id="tasks"></tbody></table><p class="mut" id="tasksEmpty"></p>
<h3>Tugas baru (admin/manajer)</h3>
<div class="row"><select id="tProject" aria-label="Proyek"></select>
<input id="tTitle" placeholder="Judul tugas" style="min-width:260px">
<select id="tAssignee" aria-label="Penanggung jawab"></select>
<select id="tPriority"><option>RENDAH</option><option selected>SEDANG</option><option>TINGGI</option><option>KRITIS</option></select>
<input id="tEstimate" type="number" min="0" step="0.5" placeholder="Estimasi jam" style="width:130px">
<input id="tDue" type="date" aria-label="Tenggat tugas">
<button onclick="submitTask()">Buat tugas</button></div>
<p class="mut" id="risk"></p></section>
<p class="err" id="err" role="alert"></p>
</div></main>
<script>
const $=id=>document.getElementById(id), rp=n=>'Rp'+Number(n||0).toLocaleString('id-ID');
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let me=null;
async function api(path,opt={}){const r=await fetch(path,{headers:{'Content-Type':'application/json'},...opt});
 const d=await r.json().catch(()=>({})); if(!r.ok) throw new Error(d.error||('HTTP '+r.status)); return d;}
async function login(){try{me=await api('/api/login',{method:'POST',body:JSON.stringify({username:$('u').value,password:$('p').value})});
 $('who').textContent=me.full_name+' ('+me.role+')';$('loginBox').hidden=true;$('app').hidden=false;loadAll();}
 catch(e){$('loginErr').textContent=e.message}}
async function loadAll(){try{$('err').textContent='';const d=await api('/api/dashboard');
 const k=[['Proyek aktif',d.proyek_aktif+' / '+d.proyek_total],['Tugas terbuka',d.tugas_terbuka],
 ['Tugas selesai',d.tugas_selesai],['Tugas terlambat',d.tugas_terlambat],
 ['Kritis terbuka',d.tugas_kritis_terbuka],['Jam kerja 7 hari',d.jam_7_hari+' jam'],
 ['Beban terberat',d.beban_anggota.length?d.beban_anggota[0].full_name+' ('+d.beban_anggota[0].tugas_terbuka+')':'-'],
 ['Proyek berisiko (≤7 hari)',d.proyek_berisiko.length]];
 $('kpis').innerHTML=k.map(x=>`<div class="card kpi"><b>${esc(x[1])}</b><span>${esc(x[0])}</span></div>`).join('');
 const [projects,users]=await Promise.all([api('/api/projects?limit=100'),api('/api/users?limit=100')]);
 $('projects').innerHTML=projects.items.map(p=>`<tr><td>${esc(p.code)}</td>
 <td><b>${esc(p.name)}</b><br><span class="mut">${esc(p.client_name)||'-'}</span></td>
 <td>${esc(p.manager_name)}</td><td>${esc(p.due_date)}</td>
 <td><div class="bar"><i style="width:${p.progres_persen}%"></i></div>${p.tugas_selesai}/${p.total_tugas} tugas (${p.progres_persen}%)</td>
 <td>${p.jam_tercatat} jam</td><td>${rp(p.biaya_tercatat)} / ${rp(p.budget)}</td>
 <td><span class="badge">${esc(p.status)}</span></td></tr>`).join('');
 $('projectsEmpty').textContent=projects.items.length?'':'Belum ada proyek.';
 $('tProject').innerHTML=projects.items.filter(p=>!['SELESAI','BATAL'].includes(p.status))
  .map(p=>`<option value="${p.id}">${esc(p.code)} — ${esc(p.name)}</option>`).join('');
 $('tAssignee').innerHTML='<option value="">(belum ditugaskan)</option>'+users.items
  .map(u=>`<option value="${u.id}">${esc(u.full_name)} (${esc(u.role)})</option>`).join('');
 $('risk').textContent=d.tugas_terlambat_list.length
  ? 'Terlambat: '+d.tugas_terlambat_list.map(t=>t.title+' ('+t.project_code+', '+t.due_date+')').join(' · ') : '';
 await loadTasks();
 }catch(e){$('err').textContent=e.message}}
async function loadTasks(){const s=$('fStatus').value;
 const tasks=await api('/api/tasks?limit=100'+(s?'&status='+s:''));
 const today=new Date().toISOString().slice(0,10);
 $('tasks').innerHTML=tasks.items.map(t=>`<tr><td><b>${esc(t.title)}</b>${t.milestone_title?'<br><span class="mut">'+esc(t.milestone_title)+'</span>':''}</td>
 <td>${esc(t.project_code)}</td><td>${esc(t.assignee_name)||'-'}</td>
 <td><span class="badge ${t.priority==='KRITIS'?'kritis':''}">${esc(t.priority)}</span></td>
 <td>${t.due_date?esc(t.due_date):'-'}${t.due_date&&t.due_date<today&&t.status!=='SELESAI'?' <span class="badge telat">TERLAMBAT</span>':''}</td>
 <td>${t.estimate_hours} / ${t.jam_tercatat} jam</td>
 <td><span class="badge">${esc(t.status)}</span></td><td>${taskActions(t)}</td></tr>`).join('');
 $('tasksEmpty').textContent=tasks.items.length?'':'Tidak ada tugas pada filter ini.';}
function taskActions(t){const next={BACKLOG:'BERJALAN',BERJALAN:'REVIEW',REVIEW:'SELESAI'}[t.status];
 let a=''; if(next)a+=`<button onclick="moveTask(${t.id},'${next}')">${{BERJALAN:'Mulai',REVIEW:'Ke review',SELESAI:'Selesaikan'}[next]}</button> `;
 if(t.status==='REVIEW')a+=`<button class="ghost" onclick="moveTask(${t.id},'BERJALAN')">Revisi</button> `;
 if(t.status!=='SELESAI')a+=`<button class="ghost" onclick="logTime(${t.id})">Catat 1 jam</button>`;
 return a||'-'}
async function act(fn){try{await fn();await loadAll()}catch(e){$('err').textContent=e.message}}
const submitProject=()=>act(()=>api('/api/projects',{method:'POST',body:JSON.stringify(
 {name:$('prName').value,client_name:$('prClient').value,manager_id:me.id,
  start_date:$('prStart').value,due_date:$('prDue').value,
  budget:+$('prBudget').value||0,hourly_rate:+$('prRate').value||0})}));
const submitTask=()=>act(()=>api('/api/tasks',{method:'POST',body:JSON.stringify(
 {project_id:+$('tProject').value,title:$('tTitle').value,
  assignee_id:$('tAssignee').value?+$('tAssignee').value:null,
  priority:$('tPriority').value,estimate_hours:+$('tEstimate').value||0,
  due_date:$('tDue').value||null})}));
const moveTask=(id,s)=>act(()=>api(`/api/tasks/${id}/status`,{method:'POST',body:JSON.stringify({status:s})}));
const logTime=id=>act(()=>api(`/api/tasks/${id}/time-logs`,{method:'POST',body:JSON.stringify({hours:1,note:'Dari papan tugas'})}));
</script></body></html>"""

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send_json(self, obj, code=200, headers=None):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        for k, v in (headers or {}).items(): self.send_header(k, v)
        self.end_headers(); self.wfile.write(body)
    def body_json(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}") if n else {}
    def current_user(self):
        m = re.search(r"session=([A-Za-z0-9_-]+)", self.headers.get("Cookie", ""))
        return SESSIONS.get(m.group(1)) if m else None
    def require(self, roles=None):
        u = self.current_user()
        if not u: self.send_json({"error": "Belum login"}, 401); return None
        if roles and u["role"] not in roles:
            self.send_json({"error": "Peran Anda tidak berhak melakukan aksi ini"}, 403); return None
        return u
    def do_GET(self):
        parsed = urlparse(self.path); path = parsed.path; qs = parse_qs(parsed.query)
        if path == "/":
            body = HTML.encode(); self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body); return
        if path == "/health": return self.send_json({"status": "ok", "app": "SIPROYEK"})
        u = self.require()
        if not u: return
        conn = connect()
        try:
            limit = min(max(int(qs.get("limit", ["50"])[0]), 1), 200)
            offset = max(int(qs.get("offset", ["0"])[0]), 0)
            if path == "/api/me": return self.send_json(u)
            if path == "/api/dashboard": return self.send_json(dashboard(conn))
            if path == "/api/users":
                rows = conn.execute("SELECT id,username,full_name,role FROM users WHERE is_active=1"
                                    " ORDER BY full_name LIMIT ? OFFSET ?", (limit, offset)).fetchall()
                return self.send_json({"items": [dict(r) for r in rows]})
            if path == "/api/projects":
                status = qs.get("status", [""])[0]
                rows = conn.execute(
                    "SELECT p.id,p.code,p.name,p.client_name,p.status,p.start_date,p.due_date,"
                    "p.budget,p.hourly_rate,u.full_name AS manager_name,"
                    "COUNT(DISTINCT t.id) AS total_tugas,"
                    "COALESCE(SUM(DISTINCT CASE WHEN t.status='SELESAI' THEN t.id END),0) AS _x,"
                    "(SELECT COUNT(*) FROM tasks tt WHERE tt.project_id=p.id AND tt.status='SELESAI')"
                    " AS tugas_selesai,"
                    "COALESCE((SELECT SUM(l.hours) FROM time_logs l JOIN tasks tt ON tt.id=l.task_id"
                    " WHERE tt.project_id=p.id),0) AS jam_tercatat"
                    " FROM projects p JOIN users u ON u.id=p.manager_id"
                    " LEFT JOIN tasks t ON t.project_id=p.id"
                    " WHERE (?='' OR p.status=?) GROUP BY p.id ORDER BY p.due_date LIMIT ? OFFSET ?",
                    (status, status, limit, offset)).fetchall()
                items = []
                for r in rows:
                    d = dict(r); d.pop("_x", None)
                    d["progres_persen"] = round(100 * d["tugas_selesai"] / d["total_tugas"], 1) \
                        if d["total_tugas"] else 0
                    d["biaya_tercatat"] = round(d["jam_tercatat"] * d["hourly_rate"])
                    items.append(d)
                return self.send_json({"items": items})
            if path == "/api/milestones":
                pid = qs.get("project_id", [""])[0]
                rows = conn.execute(
                    "SELECT m.id,m.project_id,m.title,m.due_date,m.status,"
                    "COUNT(t.id) AS total_tugas,"
                    "COALESCE(SUM(t.status='SELESAI'),0) AS tugas_selesai"
                    " FROM milestones m LEFT JOIN tasks t ON t.milestone_id=m.id"
                    " WHERE (?='' OR m.project_id=CAST(? AS INTEGER))"
                    " GROUP BY m.id ORDER BY m.due_date LIMIT ? OFFSET ?",
                    (pid, pid, limit, offset)).fetchall()
                return self.send_json({"items": [dict(r) for r in rows]})
            if path == "/api/tasks":
                status = qs.get("status", [""])[0]
                pid = qs.get("project_id", [""])[0]
                rows = conn.execute(
                    "SELECT t.id,t.project_id,t.title,t.description,t.priority,t.status,"
                    "t.estimate_hours,t.due_date,p.code AS project_code,p.name AS project_name,"
                    "u.full_name AS assignee_name,m.title AS milestone_title,"
                    "COALESCE((SELECT SUM(hours) FROM time_logs WHERE task_id=t.id),0) AS jam_tercatat,"
                    "(SELECT COUNT(*) FROM task_dependencies d JOIN tasks dt ON dt.id=d.depends_on_id"
                    " WHERE d.task_id=t.id AND dt.status<>'SELESAI') AS penghalang"
                    " FROM tasks t JOIN projects p ON p.id=t.project_id"
                    " LEFT JOIN users u ON u.id=t.assignee_id"
                    " LEFT JOIN milestones m ON m.id=t.milestone_id"
                    " WHERE (?='' OR t.status=?) AND (?='' OR t.project_id=CAST(? AS INTEGER))"
                    " ORDER BY CASE t.priority WHEN 'KRITIS' THEN 0 WHEN 'TINGGI' THEN 1"
                    " WHEN 'SEDANG' THEN 2 ELSE 3 END, t.due_date IS NULL, t.due_date, t.id"
                    " LIMIT ? OFFSET ?",
                    (status, status, pid, pid, limit, offset)).fetchall()
                return self.send_json({"items": [dict(r) for r in rows]})
            m = re.fullmatch(r"/api/tasks/(\d+)/comments", path)
            if m:
                rows = conn.execute(
                    "SELECT c.id,c.body,c.created_at,u.full_name FROM comments c"
                    " JOIN users u ON u.id=c.user_id WHERE c.task_id=?"
                    " ORDER BY c.created_at,c.id LIMIT ? OFFSET ?",
                    (int(m.group(1)), limit, offset)).fetchall()
                return self.send_json({"items": [dict(r) for r in rows]})
            if path == "/api/audit":
                if u["role"] != "admin": return self.send_json({"error": "Khusus admin"}, 403)
                rows = conn.execute("SELECT a.id,a.action,a.entity,a.entity_id,a.detail,a.created_at,u.username"
                    " FROM audit_log a LEFT JOIN users u ON u.id=a.user_id ORDER BY a.id DESC LIMIT ? OFFSET ?",
                    (limit, offset)).fetchall()
                return self.send_json({"items": [dict(r) for r in rows]})
            if path in ("/api/export/projects.csv", "/api/export/tasks.csv"):
                out = io.StringIO(); w = csv.writer(out)
                if path.endswith("projects.csv"):
                    w.writerow(["kode", "proyek", "klien", "manajer", "status", "mulai", "tenggat",
                                "anggaran", "tarif_per_jam", "total_tugas", "tugas_selesai", "jam_tercatat"])
                    rows = conn.execute(
                        "SELECT p.code,p.name,p.client_name,u.full_name,p.status,p.start_date,p.due_date,"
                        "p.budget,p.hourly_rate,(SELECT COUNT(*) FROM tasks WHERE project_id=p.id),"
                        "(SELECT COUNT(*) FROM tasks WHERE project_id=p.id AND status='SELESAI'),"
                        "COALESCE((SELECT SUM(l.hours) FROM time_logs l JOIN tasks t ON t.id=l.task_id"
                        " WHERE t.project_id=p.id),0) FROM projects p JOIN users u ON u.id=p.manager_id"
                        " ORDER BY p.due_date LIMIT 5000").fetchall()
                    fname = "proyek-siproyek.csv"
                else:
                    w.writerow(["id", "tugas", "proyek", "penanggung_jawab", "prioritas", "status",
                                "estimasi_jam", "jam_tercatat", "tenggat"])
                    rows = conn.execute(
                        "SELECT t.id,t.title,p.code,COALESCE(u.full_name,''),t.priority,t.status,"
                        "t.estimate_hours,COALESCE((SELECT SUM(hours) FROM time_logs WHERE task_id=t.id),0),"
                        "COALESCE(t.due_date,'') FROM tasks t JOIN projects p ON p.id=t.project_id"
                        " LEFT JOIN users u ON u.id=t.assignee_id ORDER BY t.id LIMIT 5000").fetchall()
                    fname = "tugas-siproyek.csv"
                w.writerows([tuple(r) for r in rows])
                body = out.getvalue().encode()
                self.send_response(200); self.send_header("Content-Type", "text/csv; charset=utf-8")
                self.send_header("Content-Disposition", f"attachment; filename={fname}")
                self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body); return
            return self.send_json({"error": "Endpoint tidak ditemukan"}, 404)
        finally: conn.close()
    def do_POST(self):
        path = urlparse(self.path).path
        try: data = self.body_json()
        except Exception: return self.send_json({"error": "JSON tidak valid"}, 400)
        conn = connect()
        try:
            if path == "/api/login":
                row = conn.execute("SELECT id,username,password_hash,full_name,role FROM users WHERE username=? AND is_active=1",
                                   (str(data.get("username", "")),)).fetchone()
                if not row or not verify_password(str(data.get("password", "")), row["password_hash"]):
                    return self.send_json({"error": "Username atau password salah"}, 401)
                token = secrets.token_urlsafe(32)
                user = {"id": row["id"], "username": row["username"], "full_name": row["full_name"], "role": row["role"]}
                SESSIONS[token] = user
                return self.send_json(user, headers={"Set-Cookie": f"session={token}; HttpOnly; Path=/; SameSite=Lax"})
            u = self.require(ROLES_WRITE)
            if not u: return
            if path == "/api/logout":
                m = re.search(r"session=([A-Za-z0-9_-]+)", self.headers.get("Cookie", ""))
                if m: SESSIONS.pop(m.group(1), None)
                return self.send_json({"ok": True})
            lead = ("admin", "manajer")
            if path == "/api/projects":
                if u["role"] not in lead:
                    return self.send_json({"error": "Hanya admin/manajer yang membuat proyek"}, 403)
                if u["role"] == "manajer":
                    data["manager_id"] = u["id"]  # manajer hanya memimpin proyeknya sendiri
                return self.send_json({"id": create_project(conn, data, u["id"])}, 201)
            m = re.fullmatch(r"/api/projects/(\d+)/(members|status|milestones)", path)
            if m:
                if u["role"] not in lead:
                    return self.send_json({"error": "Hanya admin/manajer yang mengelola proyek"}, 403)
                pid, action = int(m.group(1)), m.group(2)
                if action == "members":
                    add_member(conn, pid, data["user_id"], data.get("role_in_project", "Anggota"), u["id"])
                    return self.send_json({"ok": True}, 201)
                if action == "status":
                    return self.send_json(set_project_status(conn, pid, data.get("status", ""), u["id"]))
                data["project_id"] = pid
                return self.send_json({"id": create_milestone(conn, data, u["id"])}, 201)
            m = re.fullmatch(r"/api/milestones/(\d+)/complete", path)
            if m:
                if u["role"] not in lead:
                    return self.send_json({"error": "Hanya admin/manajer yang menutup milestone"}, 403)
                complete_milestone(conn, int(m.group(1)), u["id"])
                return self.send_json({"ok": True})
            if path == "/api/tasks":
                if u["role"] not in lead:
                    return self.send_json({"error": "Hanya admin/manajer yang membuat tugas"}, 403)
                return self.send_json({"id": create_task(conn, data, u["id"])}, 201)
            m = re.fullmatch(r"/api/tasks/(\d+)/(status|assign|dependencies|time-logs|comments)", path)
            if m:
                task_id, action = int(m.group(1)), m.group(2)
                if action == "status":
                    return self.send_json(set_task_status(conn, task_id, data.get("status", ""), actor=u))
                if action == "assign":
                    if u["role"] not in lead:
                        return self.send_json({"error": "Hanya admin/manajer yang menugaskan"}, 403)
                    assign_task(conn, task_id, data.get("assignee_id"), u["id"])
                    return self.send_json({"ok": True})
                if action == "dependencies":
                    if u["role"] not in lead:
                        return self.send_json({"error": "Hanya admin/manajer yang mengatur dependensi"}, 403)
                    add_dependency(conn, task_id, data["depends_on_id"], u["id"])
                    return self.send_json({"ok": True}, 201)
                if action == "time-logs":
                    return self.send_json({"id": log_time(conn, task_id, data, actor=u)}, 201)
                return self.send_json({"id": add_comment(conn, task_id, data.get("body", ""), actor=u)}, 201)
            return self.send_json({"error": "Endpoint tidak ditemukan"}, 404)
        except (ValueError, KeyError, TypeError) as e:
            conn.rollback(); return self.send_json({"error": str(e)}, 400)
        except sqlite3.IntegrityError as e:
            conn.rollback(); return self.send_json({"error": f"Data melanggar aturan database: {e}"}, 400)
        finally: conn.close()

def main():
    from seed import seed
    conn = init_db(); seed(conn); conn.close()
    port = int(os.environ.get("PORT", "8009"))
    print(f"SIPROYEK berjalan di http://127.0.0.1:{port}")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()

if __name__ == "__main__":
    main()
