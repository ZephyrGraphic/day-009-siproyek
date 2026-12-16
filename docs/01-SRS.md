# SRS — SIPROYEK (Manajemen Proyek & Tugas)

Hari ke-9 Program 365 Aplikasi Enterprise (16 Desember 2026).

## Masalah bisnis
Studio/agensi kecil mengelola banyak proyek klien lewat chat dan spreadsheet: tenggat terlewat tanpa peringatan, beban anggota tidak terlihat, jam kerja tidak tercatat sehingga anggaran bocor diam-diam, dan tugas yang menunggu tugas lain baru ketahuan saat sudah terlambat.

## Aktor
- **admin** — pemilik studio; semua akses + audit log.
- **manajer** (PM) — membuat/memimpin proyeknya, mengelola anggota, milestone, tugas, dependensi.
- **anggota** — mengubah status tugasnya sendiri, mencatat jam kerjanya, berkomentar di proyeknya.
- **viewer** — hanya membaca (mis. klien/pengamat internal).

## Kebutuhan fungsional
1. Proyek berkode unik (PRJ-…), klien, manajer (wajib peran admin/manajer), rentang tanggal valid, anggaran + tarif per jam, status PERENCANAAN/AKTIF/PAUSE/SELESAI/BATAL; SELESAI hanya bila tidak ada tugas terbuka.
2. Anggota proyek dengan peran di proyek; penanggung jawab tugas wajib anggota.
3. Milestone bertenggat ≤ tenggat proyek; ditutup hanya bila tugasnya selesai semua.
4. Tugas: prioritas RENDAH–KRITIS, estimasi jam, tenggat ≤ tenggat proyek, alur BACKLOG→BERJALAN→REVIEW→SELESAI (REVIEW boleh revisi ke BERJALAN), tidak bisa lompat status.
5. Dependensi antar tugas satu proyek, anti-siklus; tugas tidak bisa SELESAI selama penghalangnya belum selesai.
6. Catatan jam kerja 0–24 jam, tanggal tidak di masa depan, pencatat wajib anggota; anggota hanya mencatat jamnya sendiri.
7. Komentar per tugas oleh anggota proyek.
8. Dashboard KPI, ekspor CSV proyek & tugas, audit log, list berpaginasi.

## Non-fungsional
Python 3.12 stdlib + SQLite, satu perintah jalan, password PBKDF2-HMAC-SHA256 200 ribu iterasi, sesi cookie HttpOnly SameSite=Lax, semua query parameterized.
