"""Seed demo SIPROYEK — tanggal relatif terhadap hari ini agar KPI selalu hidup."""
from datetime import date, timedelta
from app import (hash_password, create_project, add_member, create_milestone,
                 create_task, add_dependency, set_task_status, log_time,
                 set_project_status, add_comment)

def d(offset):
    return (date.today() + timedelta(days=offset)).isoformat()

def seed(conn):
    if conn.execute("SELECT id FROM users LIMIT 1").fetchone():
        return
    users = {}
    for username, pw, name, role in [
            ("admin", "admin123", "Admin Studio", "admin"),
            ("manajer", "manajer123", "Raka Pradana (PM)", "manajer"),
            ("anggota", "anggota123", "Sinta Dewi (Developer)", "anggota"),
            ("bima", "bima123", "Bima Aditya (Developer)", "anggota"),
            ("laras", "laras123", "Laras Ayu (UI/UX)", "anggota"),
            ("viewer", "viewer123", "Pengamat", "viewer")]:
        cur = conn.execute("INSERT INTO users(username,password_hash,full_name,role) VALUES(?,?,?,?)",
                           (username, hash_password(pw), name, role))
        users[username] = cur.lastrowid
    conn.commit()
    admin = {"id": users["admin"], "role": "admin"}

    # Proyek 1: aktif, tenggat dekat (berisiko), ada tugas terlambat & kritis
    p1 = create_project(conn, {"code": "PRJ-WEB01", "name": "Website Company Profile & Katalog",
        "client_name": "PT Sukabumi Agro Lestari", "manager_id": users["manajer"],
        "start_date": d(-21), "due_date": d(5), "budget": 45000000, "hourly_rate": 150000,
        "description": "Redesign website + katalog produk dengan CMS."})
    for uname, role in [("anggota", "Lead Developer"), ("bima", "Developer"), ("laras", "UI/UX")]:
        add_member(conn, p1, users[uname], role)
    set_project_status(conn, p1, "AKTIF")
    m1 = create_milestone(conn, {"project_id": p1, "title": "Desain & Prototipe", "due_date": d(-10)})
    m2 = create_milestone(conn, {"project_id": p1, "title": "Pengembangan & UAT", "due_date": d(3)})
    t = {}
    def task(pid, title, assignee, priority, est, due, milestone=None):
        return create_task(conn, {"project_id": pid, "title": title,
            "assignee_id": users[assignee] if assignee else None, "priority": priority,
            "estimate_hours": est, "due_date": d(due), "milestone_id": milestone})
    t["riset"] = task(p1, "Riset kompetitor & sitemap", "laras", "TINGGI", 8, -18, m1)
    t["desain"] = task(p1, "Desain UI halaman utama & katalog", "laras", "KRITIS", 16, -12, m1)
    t["fe"] = task(p1, "Implementasi frontend katalog", "anggota", "KRITIS", 24, -2, m2)
    t["cms"] = task(p1, "Integrasi CMS & unggah produk", "bima", "TINGGI", 16, 2, m2)
    t["seo"] = task(p1, "SEO dasar & analytics", "bima", "SEDANG", 6, 4, m2)
    t["uat"] = task(p1, "UAT bersama klien", "anggota", "TINGGI", 8, 5, m2)
    add_dependency(conn, t["fe"], t["desain"])
    add_dependency(conn, t["uat"], t["cms"])
    for key in ("riset", "desain"):
        for s in ("BERJALAN", "REVIEW", "SELESAI"):
            set_task_status(conn, t[key], s, actor=admin)
    set_task_status(conn, t["fe"], "BERJALAN", actor=admin)
    set_task_status(conn, t["cms"], "BERJALAN", actor=admin)
    set_task_status(conn, t["cms"], "REVIEW", actor=admin)
    for task_id, uname, hours, off, note in [
            (t["riset"], "laras", 7.5, -17, "Benchmark 5 kompetitor"),
            (t["desain"], "laras", 15, -13, "Figma hi-fi + design system"),
            (t["fe"], "anggota", 18, -3, "Komponen katalog & filter"),
            (t["fe"], "anggota", 6, -1, "Perbaikan responsif mobile"),
            (t["cms"], "bima", 12, -2, "Skema produk & import CSV")]:
        log_time(conn, task_id, {"user_id": users[uname], "hours": hours,
                                 "logged_date": d(off), "note": note}, actor=admin)
    add_comment(conn, t["fe"], "Filter katalog selesai, tinggal halaman detail produk.",
                {"id": users["anggota"], "role": "anggota"})

    # Proyek 2: aktif jangka menengah
    p2 = create_project(conn, {"code": "PRJ-APP02", "name": "Aplikasi Absensi Karyawan",
        "client_name": "CV Berkah Logistik", "manager_id": users["manajer"],
        "start_date": d(-7), "due_date": d(35), "budget": 80000000, "hourly_rate": 175000})
    for uname, role in [("anggota", "Backend"), ("bima", "Mobile")]:
        add_member(conn, p2, users[uname], role)
    set_project_status(conn, p2, "AKTIF")
    a1 = task(p2, "Desain skema database & API", "anggota", "TINGGI", 12, 3)
    a2 = task(p2, "Modul check-in GPS", "bima", "KRITIS", 20, 14)
    a3 = task(p2, "Dashboard rekap HRD", None, "SEDANG", 14, 28)
    add_dependency(conn, a2, a1)
    set_task_status(conn, a1, "BERJALAN", actor=admin)
    log_time(conn, a1, {"user_id": users["anggota"], "hours": 5, "logged_date": d(-1),
                        "note": "ERD + kontrak API"}, actor=admin)

    # Proyek 3: perencanaan
    p3 = create_project(conn, {"code": "PRJ-ERP03", "name": "Migrasi ERP Gudang",
        "client_name": "PT Cakra Distribusi", "manager_id": users["admin"],
        "start_date": d(7), "due_date": d(90), "budget": 250000000, "hourly_rate": 200000})
    add_member(conn, p3, users["manajer"], "Analis Bisnis")
    task(p3, "Pemetaan proses gudang saat ini", "manajer", "TINGGI", 16, 21)

    # Proyek 4: selesai (riwayat)
    p4 = create_project(conn, {"code": "PRJ-LP04", "name": "Landing Page Promo Ramadan",
        "client_name": "Toko Berkah Sukabumi", "manager_id": users["manajer"],
        "start_date": d(-40), "due_date": d(-25), "budget": 12000000, "hourly_rate": 125000})
    add_member(conn, p4, users["laras"], "UI/UX")
    set_project_status(conn, p4, "AKTIF")
    l1 = task(p4, "Desain & copy landing page", "laras", "SEDANG", 10, -30)
    for s in ("BERJALAN", "REVIEW", "SELESAI"):
        set_task_status(conn, l1, s, actor=admin)
    log_time(conn, l1, {"user_id": users["laras"], "hours": 9, "logged_date": d(-31),
                        "note": "Selesai sebelum tenggat"}, actor=admin)
    set_project_status(conn, p4, "SELESAI")
