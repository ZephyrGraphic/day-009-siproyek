# SIPROYEK — Manajemen Proyek & Tugas

Hari ke-9 Program 365 Aplikasi Enterprise. Aplikasi manajemen proyek untuk studio/agensi: proyek berkode unik dengan klien, manajer, anggaran & tarif per jam; anggota proyek; milestone; tugas berprioritas dengan alur BACKLOG→BERJALAN→REVIEW→SELESAI dan dependensi anti-siklus yang menghalangi penyelesaian; catatan jam kerja; komentar per tugas; dashboard KPI (tugas terlambat, kritis terbuka, proyek berisiko ≤7 hari, beban anggota, anggaran terpakai); ekspor CSV; RBAC empat peran; audit log.

## Screenshot

**Halaman login**

![Halaman login](docs/screenshots/login.png)

**Dashboard KPI dan daftar proyek berprogres**

![Dashboard KPI dan daftar proyek berprogres](docs/screenshots/dashboard.png)

**Papan tugas dengan prioritas dan status**

![Papan tugas dengan prioritas dan status](docs/screenshots/tugas.png)

## Menjalankan
```bash
python3 app.py
# buka http://127.0.0.1:8009
```
Port dapat diganti lewat variabel `PORT`, lokasi database lewat `SIPROYEK_DB`. Database SQLite dibuat dan di-seed otomatis pada jalan pertama (seed butuh beberapa detik untuk hashing akun demo). Alternatif Docker: `docker build -t siproyek . && docker run -p 8009:8009 siproyek`.

## Akun demo (ganti sebelum produksi)
| Username | Password | Peran |
|---|---|---|
| admin | admin123 | admin |
| manajer | manajer123 | manajer |
| anggota | anggota123 | anggota |
| viewer | viewer123 | viewer |

## Fitur inti
- Proyek: kode unik, manajer wajib peran admin/manajer, tenggat ≥ tanggal mulai, status PERENCANAAN/AKTIF/PAUSE/SELESAI/BATAL; SELESAI hanya bila tidak ada tugas terbuka.
- Anggota & milestone: penanggung jawab tugas wajib anggota proyek; tenggat milestone/tugas tidak boleh melewati tenggat proyek; milestone ditutup hanya bila tugasnya selesai.
- Tugas: prioritas RENDAH/SEDANG/TINGGI/KRITIS, estimasi jam, alur status tidak bisa lompat, REVIEW boleh revisi; dependensi satu proyek, anti-siklus, menghalangi status SELESAI.
- Jam kerja 0–24 jam per catatan, tidak boleh tanggal masa depan; anggota hanya menggerakkan tugas dan mencatat jamnya sendiri; komentar oleh anggota proyek.
- Dashboard KPI dihitung saat dibaca (progres, terlambat, berisiko, beban, biaya = jam × tarif vs anggaran), ekspor CSV proyek & tugas, audit log khusus admin, list berpaginasi.

## Pengujian
```bash
python3 -m unittest discover -s tests -v
```
22 unittest aturan bisnis lulus; uji asap HTTP dan audit jujur ada di `docs/06-AUDIT.md`.

## Dokumen
`docs/01-SRS.md` · `docs/02-ANALISIS-SISTEM.md` · `docs/03-ARSITEKTUR-DATABASE.md` · `docs/04-ANALISIS-DATA.md` · `docs/05-UIUX.md` · `docs/06-AUDIT.md` · skema di `schema.sql`.
