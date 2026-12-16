# Arsitektur Database — SIPROYEK

Mengikuti skill database-architecture: pola query dulu, baru skema. SQLite (embedded, satu file) sesuai stack baku pipeline; pola yang sama pindah ke PostgreSQL tanpa perubahan konsep.

## Pola query utama
1. Dashboard: hitung tugas terbuka/terlambat/kritis (`tasks(status,due_date)`), jam 7 hari (`time_logs(logged_date)`), proyek tenggat ≤7 hari (`projects(status,due_date)`).
2. Daftar proyek + progres: join tasks per proyek, agregat selesai; jam tercatat via subquery time_logs.
3. Papan tugas terurut prioritas lalu tenggat, filter status/proyek (`tasks(project_id,status)`, `tasks(assignee_id,status)` untuk beban anggota).
4. Cek penghalang dependensi (`task_dependencies(task_id)` join status tugas tujuan).
5. Audit terbaru (`audit_log(created_at)`).

## Skema (3NF, lihat schema.sql)
users, projects, project_members (PK gabungan), milestones, tasks, task_dependencies (PK gabungan + CHECK anti self-loop), time_logs, comments, audit_log. FK + UNIQUE (username, kode proyek) + CHECK (status, prioritas, jam 0–24, tenggat≥mulai) aktif. Progres & biaya tidak disimpan — dihitung dari tasks/time_logs agar tidak basi. Index hanya pada kolom WHERE/JOIN/ORDER BY nyata di atas. Semua query parameterized, tanpa SELECT *, list LIMIT/OFFSET (maks 200).
