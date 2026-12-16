# Audit — SIPROYEK

Tanggal: 16 Desember 2026 (Hari ke-9).

## Pengujian (angka apa adanya)
- **22 unittest LULUS** (±35 dtk; lambat karena seed meng-hash 6 password PBKDF2 per test): dashboard seed, progres proyek, kode unik, tenggat mundur, peran manajer, tugas ke proyek selesai, penanggung jawab bukan anggota, tenggat tugas melewati proyek, milestone proyek lain, lompat status, revisi REVIEW, dependensi menghalangi selesai, dependensi siklus, anggota hanya tugas sendiri, proyek/milestone tidak bisa ditutup dengan tugas terbuka, milestone selesai, validasi jam kerja (0/negatif/>24/masa depan/bukan anggota), anggota catat jam sendiri, anggota ganda, komentar, hash password.
- **Uji asap HTTP lulus** terhadap server berjalan di port 8009: health ok, tanpa login 401, login salah 401, login admin 200, 6 endpoint GET 200 (dashboard, projects, tasks, milestones, users, audit), CSV proyek 5 baris & tugas 12 baris, viewer buat proyek 403, anggota buat tugas 403, lompat status BACKLOG→SELESAI 400, penghalang dependensi UAT terdeteksi 1.
- **Screenshot Playwright Chromium 1440×900** terverifikasi visual: login, dashboard (KPI + 4 proyek berprogres), papan tugas (11 tugas, badge KRITIS/TERLAMBAT) — semua terisi data seed.

## Keamanan
- Password PBKDF2-HMAC-SHA256 200.000 iterasi + salt acak; verifikasi compare_digest.
- Sesi token acak, cookie HttpOnly + SameSite=Lax; RBAC ditegakkan server (viewer baca saja, anggota hanya tugas/jamnya, manajer hanya memimpin proyeknya, audit khusus admin).
- Semua query parameterized; tidak ada SELECT *; output HTML di-escape; list berpaginasi (maks 200).

## Sisa risiko (jujur)
- Password demo wajib diganti sebelum produksi; belum ada UI kelola pengguna/ganti password.
- HTTP lokal tanpa TLS — jangan expose ke internet tanpa reverse proxy TLS.
- Belum ada CSRF token (mitigasi sebagian SameSite=Lax) dan rate limit login.
- Sesi in-memory: restart server = semua logout; satu proses saja.
- Viewer dapat membaca semua proyek/komentar — belum ada pembatasan per proyek untuk viewer.
- Biaya tercatat memakai satu tarif per jam per proyek (bukan tarif per orang); belum ada notifikasi tenggat, lampiran, atau Gantt chart.
- Seed pertama butuh beberapa detik karena hashing 6 akun demo.

## Vonis
**LULUS DENGAN CATATAN** — fitur inti berfungsi dan teruji; catatan di atas wajib ditangani sebelum dipakai produksi sungguhan.
