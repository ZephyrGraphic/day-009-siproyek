# UI/UX — SIPROYEK

Mengikuti skill enterprise-ui: layar kerja yang tenang, padat, dan konsisten; data adalah isi utama, bukan dekorasi.

- Satu halaman: KPI di atas (8 kartu), tabel proyek dengan progress bar, papan tugas dengan filter status — urutan mengikuti pertanyaan PM: "bagaimana keadaan keseluruhan → proyek mana yang bermasalah → tugas apa yang harus digerakkan".
- Status & prioritas sebagai badge teks (bukan warna saja); KRITIS dan TERLAMBAT diberi badge merah + label eksplisit.
- Aksi tugas kontekstual per status (Mulai / Ke review / Selesaikan / Revisi / Catat 1 jam) — tidak ada tombol mati.
- Keadaan kosong ditulis manusiawi ("Belum ada proyek.", "Tidak ada tugas pada filter ini."); error server tampil apa adanya di area role=alert; KPI aria-live.
- Form pembuatan proyek/tugas sebaris dengan label aria; fokus keyboard terlihat; tabel mengecil di layar sempit.
- Satu palet biru-abu konsisten, tanpa gradasi/emoji ikon.
