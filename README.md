# Sistem Pengolah Data Analitik SMK Lugina (Dalina)

Folder proyek ini berisi layanan pengolah data di balik layar (backend) untuk dashboard pemetaan hasil evaluasi di SMK Lugina. Tugas utamanya adalah menerima data mentah, menghitung ringkasan angka, lalu mengirim hasilnya agar siap ditampilkan di halaman website dashboard.

Seluruh layanan sudah digabungkan dalam satu pintu utama sehingga website tampilan depan cukup terhubung ke satu alamat saja.

## Layanan yang Tersedia

1. Pemetaan Technostress dan Word Cloud (`technostress-wordcloud-system`)
   Mengolah file survei siswa (Excel atau CSV sesuai template) yang berisi jawaban skala Likert (1-5) per pertanyaan dan jawaban esai. Sistem mengelompokkan tingkat stres siswa (Rendah, Sedang, Tinggi), memetakan nilai tiap pertanyaan pada grafik sebaran untuk melihat bagian mana yang masih dirasa kurang oleh siswa, serta merangkum keluhan utama menjadi gambar awan kata.

2. Pemetaan Hasil UKK / Uji Kompetensi Keahlian (`ukk-system`)
   Mengolah data nilai ujian praktik siswa, baik dari unggahan file Excel/CSV maupun data yang dikirim langsung. Sistem otomatis menyusun ringkasan nilai per tahun, pembagian predikat kompetensi (Belum Kompeten, Cukup Kompeten, Kompeten, Sangat Kompeten), sebaran nilai, serta perbandingan antar paket soal.

3. Asesmen UI/UX (Tahap Berikutnya)
   Struktur proyek sudah disiapkan agar layanan penilaian UI/UX dapat ditambahkan sebagai folder baru tanpa mengganggu dua layanan yang sudah berjalan.

## Susunan Folder dan File Utama

- `main.py` : Pintu utama untuk menyalakan seluruh layanan pengolah data sekaligus.
- `technostress-wordcloud-system/` : Folder khusus pengolahan data survei Technostress dan gambar awan kata.
- `ukk-system/` : Folder khusus pengolahan nilai dan tren hasil UKK.
- `doc/` : Kumpulan dokumen laporan, rancangan alur, dan catatan uji internal.
- `archive/` : Tempat menyimpan file dan data contoh lama yang sudah tidak dipakai pada versi terbaru.
- `requirements.txt` : Daftar komponen pendukung yang perlu dipasang sebelum sistem dijalankan.

## Cara Menjalankan

1. Pasang komponen pendukung (cukup dilakukan satu kali dari folder utama):

```bash
pip install -r requirements.txt
```

2. Nyalakan layanan utama dari folder utama:

```bash
python main.py
```

3. Buka alamat berikut di browser untuk memastikan layanan sudah aktif:

- Cek status layanan: `http://localhost:8000`
- Halaman panduan dan uji coba layanan: `http://localhost:8000/docs`
- Halaman panduan baca alternatif: `http://localhost:8000/redoc`

## Alamat Layanan yang Disediakan

Saat program utama berjalan di `http://localhost:8000`, berikut daftar alamat yang dipakai oleh dashboard website:

- `/api/health` : Mengecek apakah seluruh layanan sedang aktif.
- `/api/technostress/template` : Mengunduh file template Excel untuk pengisian data survei Technostress.
- `/api/technostress/sample` : Mengambil contoh hasil pemetaan survei Technostress.
- `/api/technostress/analyze` : Mengolah unggahan file survei Technostress (Excel atau CSV) menjadi ringkasan tingkat stres, sebaran nilai per pertanyaan, dan gambar awan kata.
- `/api/ukk/sample` : Mengambil contoh data dan hasil pemetaan nilai UKK.
- `/api/ukk/analyze` : Mengolah data nilai UKK yang dikirim langsung dari aplikasi.
- `/api/ukk/analyze/upload` : Mengolah data nilai UKK dari unggahan file Excel atau CSV.

Penjelasan lengkap mengenai format data yang perlu dikirim, contoh isian, hingga tombol simulasi uji coba langsung sudah tersedia di halaman `http://localhost:8000/docs` saat program dijalankan.

## Menjalankan Tampilan Percobaan Mandiri

Jika ingin mencoba atau melihat tampilan olah data secara langsung per modul tanpa website utama, masuk ke folder `technostress-wordcloud-system` atau `ukk-system`, lalu jalankan:

```bash
streamlit run app.py
```
