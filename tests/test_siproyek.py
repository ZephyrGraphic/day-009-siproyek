import os, sys, tempfile, unittest
from datetime import date, timedelta
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import app
from seed import seed

def d(off): return (date.today() + timedelta(days=off)).isoformat()

class SiproyekTest(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix=".db"); os.close(fd)
        self.conn = app.init_db(self.path); seed(self.conn)
        self.uid = {r["username"]: r["id"] for r in
                    self.conn.execute("SELECT id,username FROM users")}
        self.admin = {"id": self.uid["admin"], "role": "admin"}
        self.p1 = self.conn.execute("SELECT id FROM projects WHERE code='PRJ-WEB01'").fetchone()["id"]

    def tearDown(self):
        self.conn.close(); os.unlink(self.path)

    def test_seed_dashboard_terisi(self):
        dash = app.dashboard(self.conn)
        self.assertEqual(dash["proyek_aktif"], 2)
        self.assertGreaterEqual(dash["tugas_terlambat"], 1)
        self.assertGreaterEqual(dash["tugas_kritis_terbuka"], 1)
        self.assertGreater(dash["jam_7_hari"], 0)
        self.assertTrue(any(p["code"] == "PRJ-WEB01" for p in dash["proyek_berisiko"]))

    def test_progres_proyek(self):
        prog = app.project_progress(self.conn, self.p1)
        self.assertEqual(prog["total_tugas"], 6)
        self.assertEqual(prog["tugas_selesai"], 2)
        self.assertAlmostEqual(prog["progres_persen"], 33.3)
        self.assertEqual(prog["jam_tercatat"], 58.5)

    def test_kode_proyek_unik(self):
        with self.assertRaises(ValueError):
            app.create_project(self.conn, {"code": "PRJ-WEB01", "name": "Duplikat",
                "manager_id": self.uid["manajer"], "start_date": d(0), "due_date": d(10)})

    def test_tenggat_sebelum_mulai_ditolak(self):
        with self.assertRaises(ValueError):
            app.create_project(self.conn, {"name": "Mundur", "manager_id": self.uid["manajer"],
                "start_date": d(10), "due_date": d(0)})

    def test_manajer_harus_peran_manajer(self):
        with self.assertRaises(ValueError):
            app.create_project(self.conn, {"name": "Salah PM", "manager_id": self.uid["anggota"],
                "start_date": d(0), "due_date": d(10)})

    def test_tugas_ke_proyek_selesai_ditolak(self):
        p4 = self.conn.execute("SELECT id FROM projects WHERE code='PRJ-LP04'").fetchone()["id"]
        with self.assertRaises(ValueError):
            app.create_task(self.conn, {"project_id": p4, "title": "Terlambat"})

    def test_penanggung_jawab_harus_anggota(self):
        with self.assertRaises(ValueError):  # viewer bukan anggota PRJ-WEB01
            app.create_task(self.conn, {"project_id": self.p1, "title": "X",
                                        "assignee_id": self.uid["viewer"]})

    def test_tenggat_tugas_melewati_proyek_ditolak(self):
        with self.assertRaises(ValueError):
            app.create_task(self.conn, {"project_id": self.p1, "title": "X", "due_date": d(60)})

    def test_milestone_proyek_lain_ditolak(self):
        m = self.conn.execute("SELECT id FROM milestones LIMIT 1").fetchone()["id"]
        p2 = self.conn.execute("SELECT id FROM projects WHERE code='PRJ-APP02'").fetchone()["id"]
        with self.assertRaises(ValueError):
            app.create_task(self.conn, {"project_id": p2, "title": "X", "milestone_id": m})

    def test_alur_status_tidak_bisa_lompat(self):
        t = app.create_task(self.conn, {"project_id": self.p1, "title": "Baru"})
        with self.assertRaises(ValueError):
            app.set_task_status(self.conn, t, "SELESAI", actor=self.admin)

    def test_review_bisa_revisi_ke_berjalan(self):
        t = self.conn.execute("SELECT id FROM tasks WHERE status='REVIEW' LIMIT 1").fetchone()["id"]
        self.assertEqual(app.set_task_status(self.conn, t, "BERJALAN", actor=self.admin)["status"],
                         "BERJALAN")

    def test_dependensi_menghalangi_selesai(self):
        uat = self.conn.execute("SELECT id FROM tasks WHERE title LIKE 'UAT%'").fetchone()["id"]
        for s in ("BERJALAN", "REVIEW"):
            app.set_task_status(self.conn, uat, s, actor=self.admin)
        with self.assertRaises(ValueError):  # menunggu Integrasi CMS (REVIEW)
            app.set_task_status(self.conn, uat, "SELESAI", actor=self.admin)

    def test_dependensi_siklus_ditolak(self):
        fe = self.conn.execute("SELECT id FROM tasks WHERE title LIKE 'Implementasi%'").fetchone()["id"]
        desain = self.conn.execute("SELECT id FROM tasks WHERE title LIKE 'Desain UI%'").fetchone()["id"]
        with self.assertRaises(ValueError):
            app.add_dependency(self.conn, desain, fe)

    def test_anggota_hanya_tugas_sendiri(self):
        cms = self.conn.execute("SELECT id FROM tasks WHERE title LIKE 'Integrasi%'").fetchone()["id"]
        sinta = {"id": self.uid["anggota"], "role": "anggota"}
        with self.assertRaises(ValueError):
            app.set_task_status(self.conn, cms, "SELESAI", actor=sinta)

    def test_proyek_tidak_bisa_tutup_ada_tugas_terbuka(self):
        with self.assertRaises(ValueError):
            app.set_project_status(self.conn, self.p1, "SELESAI")

    def test_milestone_tidak_bisa_tutup_ada_tugas_terbuka(self):
        m2 = self.conn.execute("SELECT id FROM milestones WHERE title LIKE 'Pengembangan%'").fetchone()["id"]
        with self.assertRaises(ValueError):
            app.complete_milestone(self.conn, m2)

    def test_milestone_selesai_setelah_tugas_selesai(self):
        m1 = self.conn.execute("SELECT id FROM milestones WHERE title LIKE 'Desain &%'").fetchone()["id"]
        app.complete_milestone(self.conn, m1)
        row = self.conn.execute("SELECT status FROM milestones WHERE id=?", (m1,)).fetchone()
        self.assertEqual(row["status"], "SELESAI")

    def test_jam_kerja_validasi(self):
        fe = self.conn.execute("SELECT id FROM tasks WHERE title LIKE 'Implementasi%'").fetchone()["id"]
        for bad in (0, -1, 25):
            with self.assertRaises(ValueError):
                app.log_time(self.conn, fe, {"user_id": self.uid["anggota"], "hours": bad},
                             actor=self.admin)
        with self.assertRaises(ValueError):  # masa depan
            app.log_time(self.conn, fe, {"user_id": self.uid["anggota"], "hours": 1,
                                         "logged_date": d(3)}, actor=self.admin)
        with self.assertRaises(ValueError):  # bukan anggota
            app.log_time(self.conn, fe, {"user_id": self.uid["viewer"], "hours": 1},
                         actor=self.admin)

    def test_anggota_catat_jam_sendiri_saja(self):
        fe = self.conn.execute("SELECT id FROM tasks WHERE title LIKE 'Implementasi%'").fetchone()["id"]
        sinta = {"id": self.uid["anggota"], "role": "anggota"}
        app.log_time(self.conn, fe, {"hours": 1.5}, actor=sinta)
        with self.assertRaises(ValueError):
            app.log_time(self.conn, fe, {"user_id": self.uid["bima"], "hours": 1}, actor=sinta)

    def test_anggota_ganda_ditolak(self):
        with self.assertRaises(ValueError):
            app.add_member(self.conn, self.p1, self.uid["anggota"])

    def test_komentar_anggota_proyek(self):
        fe = self.conn.execute("SELECT id FROM tasks WHERE title LIKE 'Implementasi%'").fetchone()["id"]
        app.add_comment(self.conn, fe, "Siap review besok.",
                        {"id": self.uid["anggota"], "role": "anggota"})
        with self.assertRaises(ValueError):
            app.add_comment(self.conn, fe, "   ", {"id": self.uid["anggota"], "role": "anggota"})

    def test_password_hash(self):
        h = app.hash_password("rahasia")
        self.assertTrue(app.verify_password("rahasia", h))
        self.assertFalse(app.verify_password("salah", h))

if __name__ == "__main__":
    unittest.main()
