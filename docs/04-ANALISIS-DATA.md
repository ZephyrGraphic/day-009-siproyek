# Analisis Data — SIPROYEK

## KPI dashboard & definisi
- **Proyek aktif / total**: status AKTIF / semua kecuali BATAL.
- **Tugas terbuka / selesai**: status ≠ SELESAI / = SELESAI.
- **Tugas terlambat**: terbuka dan due_date < hari ini.
- **Kritis terbuka**: terbuka dan prioritas KRITIS — antrean eskalasi PM.
- **Jam kerja 7 hari**: SUM(time_logs.hours) 7 hari terakhir termasuk hari ini.
- **Proyek berisiko**: belum final dan tenggat ≤ 7 hari, beserta sisa tugasnya.
- **Beban anggota**: tugas terbuka + total estimasi jam per penanggung jawab.
- **Anggaran terpakai**: jam tercatat × tarif per jam proyek vs anggaran.
- **Progres proyek**: % tugas selesai (jumlah) dan % berbobot estimasi jam.

## Insight dari data seed
PRJ-WEB01 tenggat 5 hari lagi dengan progres 33% (2/6 tugas) dan tugas frontend kritis sudah terlambat 2 hari — kombinasi klasik proyek yang akan molor; dashboard menampilkannya sebagai berisiko + terlambat sekaligus. Biaya tercatat PRJ-WEB01 = 58,5 jam × Rp150.000 = Rp8.775.000 dari anggaran Rp45.000.000 (±20%) — sehat secara biaya, berisiko secara jadwal. Beban terbuka menumpuk di penanggung jawab tugas kritis; PM sebaiknya menggeser tugas SEDANG sebelum menambah tugas baru.
