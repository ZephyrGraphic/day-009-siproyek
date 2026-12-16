# Analisis Sistem — SIPROYEK

## Proses saat ini vs usulan
Saat ini: tenggat di kepala PM, progres ditanya lewat chat, jam kerja direkap akhir bulan dari ingatan. Usulan: satu papan proyek+tugas dengan progres terhitung dari status tugas, peringatan terlambat/berisiko otomatis, dan biaya tercatat = jam × tarif dibandingkan anggaran secara real-time.

## Use case inti
PM membuat proyek → tambah anggota → milestone → tugas + penanggung jawab + dependensi → anggota menggerakkan status & mencatat jam → PM memantau dashboard (terlambat, kritis, beban, anggaran) → milestone & proyek ditutup setelah tugas selesai.

## Surface-area scan
- Sumber data: input manual PM/anggota; tidak ada integrasi eksternal.
- Komponen bersama: users dipakai sebagai manajer, anggota, penanggung jawab, pencatat jam, komentator — satu tabel, peran global + peran di proyek terpisah.
- Kesegaran data: progres/KPI dihitung saat dibaca dari status & time_logs, tidak ada kolom cache yang bisa basi.
- Privasi: komentar & jam kerja internal; viewer bisa membaca semua — batasi akun viewer untuk pihak tepercaya.
- Edge state: proyek tanpa tugas (progres 0%), tugas tanpa penanggung jawab/tenggat (diizinkan, tampil '-'), estimasi 0 (progres estimasi null), proyek SELESAI/BATAL menolak tugas/anggota/jam baru, dependensi siklus ditolak.
