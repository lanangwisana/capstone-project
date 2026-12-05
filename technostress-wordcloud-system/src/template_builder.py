import io
from typing import List, Dict, Any

import pandas as pd

LIKERT_QUESTIONS = [
    "[Q][Likert] Bagaimana kesiapan anak dalam menjalani pelajaran hari ini?",
    "[Q][Likert] Seberapa nyaman anak menggunakan aplikasi pembelajaran sekolah?",
    "[Q][Likert] Apakah beban tugas digital harian terasa seimbang dan dapat dikelola?",
    "[Q][Likert] Apakah waktu istirahat anak terjaga dari gangguan notifikasi di luar jam sekolah?",
    "[Q][Likert] Seberapa mudah anak memahami panduan dan fitur aplikasi belajar?",
    "[Q][Likert] Seberapa stabil jaringan dan perangkat yang digunakan saat pembelajaran?",
]

ESSAY_COLUMNS = [
    "[Q][Essay] Apa kendala utama yang dirasakan saat menggunakan sistem pembelajaran?",
    "[Q][Essay] Bagaimana pengalaman belajar digital Anda selama ini?",
]


def get_sample_records() -> List[Dict[str, Any]]:
    """Menghasilkan 25 data contoh siswa lengkap dengan kolom [Q][Likert], [Q][Essay], kalkulasi, dan kategori."""
    rows_raw = [
        ("RES-001", "Aditya Pratama", "2026-10-22 08:30:00", [2, 1, 2, 1, 2, 2], "Sistem sering error saat jam sibuk dan aplikasi lemot membuat saya sangat lelah dan pusing saat belajar", "Notifikasi tugas masuk terus di malam hari bikin waktu istirahat tidur terganggu dan tidak tenang", 4.3, "Stress tinggi"),
        ("RES-002", "Budi Santoso", "2026-10-22 08:35:00", [5, 5, 4, 5, 5, 4], "Tidak ada kendala berarti, aplikasi pembelajaran berjalan lancar dan mudah digunakan", "Fitur materi digital sangat membantu belajar mandiri di rumah jadi lebih cepat dan menyenangkan", 1.3, "Stress rendah"),
        ("RES-003", "Citra Dewi", "2026-10-22 08:40:00", [2, 2, 1, 2, 2, 2], "Beban tugas numpuk tiada henti di aplikasi, kuota boros dan hp cepat panas membuat stres berat", "Rasanya waktu luang habis terus di depan layar laptop, sangat lelah mental dan mata pusing", 4.2, "Stress tinggi"),
        ("RES-004", "Dika Prasetyo", "2026-10-22 08:45:00", [4, 4, 4, 5, 4, 5], "Hanya kendala sinyal kadang lambat kalau cuaca buruk, selebihnya sistem cukup stabil", "Aplikasi ini cukup praktis untuk mengumpulkan tugas harian dan berdiskusi dengan teman", 1.7, "Stress rendah"),
        ("RES-005", "Eka Rahmawati", "2026-10-22 08:50:00", [1, 2, 1, 1, 2, 1], "Guru sering kirim tugas lewat grup chat di hari libur dan malam hari tanpa batas waktu", "Saya merasa sangat tertekan dan cemas karena seperti dipaksa harus selalu online memantau hp", 4.6, "Stress tinggi"),
        ("RES-006", "Farhan Maulana", "2026-10-22 08:55:00", [5, 5, 5, 4, 5, 4], "Aplikasi sangat ringan dan jarang crash, panduan penggunaan awal juga sangat jelas", "Proses belajar kelompok jadi lebih efisien dan koordinasi tugas berjalan sangat rapi", 1.4, "Stress rendah"),
        ("RES-007", "Gita Savitri", "2026-10-22 09:00:00", [2, 2, 2, 2, 1, 2], "Banyak fitur baru di aplikasi yang membingungkan tanpa panduan jelas, sering gagal submit tugas", "Sangat frustrasi dan emosi setiap kali sistem tiba-tiba error saat deadline ujian sudah dekat", 4.1, "Stress tinggi"),
        ("RES-008", "Hadi Wijaya", "2026-10-22 09:05:00", [3, 3, 3, 3, 3, 4], "Kadang server sekolah lambat saat semua siswa login bersamaan di pagi hari", "Pengalaman belajar cukup lumayan meskipun harus sabar menunggu loading materi terbuka", 2.8, "Stress sedang"),
        ("RES-009", "Intan Permata", "2026-10-22 09:10:00", [2, 1, 2, 2, 1, 2], "Merasa tertinggal dan cemas tidak mampu memahami teknologi baru yang sering ganti-ganti aturan", "Belajar terasa terbebani karena tuntutan serba cepat dan takut nilai tugas turun drastis", 4.3, "Stress tinggi"),
        ("RES-010", "Joko Susilo", "2026-10-22 09:15:00", [4, 5, 4, 4, 5, 5], "Materi pelajaran mudah diakses kapan saja, tampilan aplikasi juga rapi dan enak dilihat", "Belajar pakai teknologi membuat saya lebih paham materi karena banyak video interaktif", 1.5, "Stress rendah"),
        ("RES-011", "Kirana Putri", "2026-10-22 09:20:00", [2, 2, 1, 1, 2, 2], "Notifikasi tugas dan pengumuman datang bertubi-tubi dari berbagai grup wa dan aplikasi sekolah", "Susah fokus belajar karena terus menerus terganggu pesan masuk sampai larut malam", 4.3, "Stress tinggi"),
        ("RES-012", "Lukman Hakim", "2026-10-22 09:25:00", [3, 3, 3, 2, 3, 3], "Terkadang bingung mencari menu pengumpulan tugas saat ada pembaruan tampilan", "Secara umum masih bisa diikuti walaupun sesekali agak ribet saat unggah file besar", 3.2, "Stress sedang"),
        ("RES-013", "Maya Sari", "2026-10-22 09:30:00", [5, 4, 5, 5, 4, 5], "Semua tugas terdata rapi dan pengingat tenggat waktu sangat membantu mengatur jadwal", "Nyaman sekali belajar secara digital karena tidak perlu repot membawa banyak buku cetak", 1.3, "Stress rendah"),
        ("RES-014", "Nanda Kurniawan", "2026-10-22 09:35:00", [1, 2, 2, 1, 1, 2], "Sistem dan kurikulum digital sering update mendadak, selalu berubah-ubah bikin bingung adaptasi", "Kepala pusing harus pelajari cara baru terus menerus sambil dikejar deadline tugas menumpuk", 4.5, "Stress tinggi"),
        ("RES-015", "Olivia Tan", "2026-10-22 09:40:00", [4, 5, 4, 5, 5, 4], "Akses e-learning sangat cepat dan stabil, jarang sekali terjadi gangguan saat ujian online", "Belajar menjadi lebih fleksibel dan mudah mengulang rekaman materi pelajaran", 1.5, "Stress rendah"),
        ("RES-016", "Pandu Wibowo", "2026-10-22 09:45:00", [2, 2, 1, 2, 2, 1], "Laptop sering hang dan aplikasi ujian lemot bikin panik waktu pengerjaan habis", "Sering merasa kewalahan dengan tugas daring yang waktunya terlalu mepet setiap hari", 4.3, "Stress tinggi"),
        ("RES-017", "Qori Amalia", "2026-10-22 09:50:00", [3, 4, 3, 3, 3, 3], "Kadang kesulitan login kalau lupa kata sandi, tapi admin cepat membantu reset akun", "Penggunaan aplikasi sekolah cukup membantu walaupun perlu penyesuaian di awal semester", 2.8, "Stress sedang"),
        ("RES-018", "Reza Mahendra", "2026-10-22 09:55:00", [2, 1, 1, 1, 2, 2], "Tugas online terlalu banyak di waktu bersamaan, harus lembur malam demi mengejar pengumpulan", "Mata cepat lelah dan mental terasa jenuh terus menatap layar hp seharian penuh", 4.5, "Stress tinggi"),
        ("RES-019", "Sinta Bella", "2026-10-22 10:00:00", [5, 5, 4, 4, 5, 5], "Antarmuka aplikasi sangat ramah pengguna dan petunjuk pengerjaan tugas sangat jelas", "Sangat terbantu dengan sistem penilaian cepat sehingga langsung tahu hasil belajar", 1.3, "Stress rendah"),
        ("RES-020", "Taufik Hidayat", "2026-10-22 10:05:00", [3, 3, 2, 3, 3, 3], "Beberapa tugas praktek agak sulit dikumpulkan lewat aplikasi karena batas ukuran file kecil", "Cukup nyaman dipakai sehari-hari hanya perlu perbaikan kecepatan unggah lampiran", 3.2, "Stress sedang"),
        ("RES-021", "Umi Kulsum", "2026-10-22 10:10:00", [2, 2, 2, 1, 1, 2], "Khawatir tertinggal pelajaran karena aplikasi terasa rumit dan tidak ada pelatihan khusus", "Sering cemas setiap kali ada tugas berbasis aplikasi baru yang belum pernah dicoba", 4.3, "Stress tinggi"),
        ("RES-022", "Vino Bastian", "2026-10-22 10:15:00", [4, 4, 5, 4, 4, 5], "Sistem berjalan stabil dan mudah diakses baik lewat komputer sekolah maupun ponsel", "Belajar jadi lebih praktis dan komunikasi dengan guru terasa lebih lancar", 1.7, "Stress rendah"),
        ("RES-023", "Wulan Guritno", "2026-10-22 10:20:00", [3, 3, 3, 3, 2, 3], "Notifikasi kadang terlambat muncul tapi materi tetap bisa dibuka dengan baik", "Pengalaman belajar cukup baik meski beberapa fitur masih perlu penjelasan lebih detail", 3.1, "Stress sedang"),
        ("RES-024", "Yoga Pratama", "2026-10-22 10:25:00", [1, 1, 1, 2, 2, 1], "Tuntutan harus multitasking buka aplikasi telekonferensi sambil ketik tugas bikin laptop hang dan lemot parah", "Sangat lelah dan pusing saat koneksi putus nyambung di tengah pengumpulan tugas penting", 4.7, "Stress tinggi"),
        ("RES-025", "Zahra Aulia", "2026-10-22 10:30:00", [5, 5, 5, 5, 4, 5], "Tidak ada hambatan teknis, semua fitur belajar digital berfungsi dengan sangat baik", "Sangat puas karena materi tersusun sistematis dan memudahkan persiapan ujian", 1.2, "Stress rendah"),
    ]

    records = []
    for rid, name, pdate, scores, e1, e2, kalk, kat in rows_raw:
        rec = {
            "id": rid,
            "name": name,
            "post_date": pdate,
        }
        for q_col, sc in zip(LIKERT_QUESTIONS, scores):
            rec[q_col] = sc
        rec[ESSAY_COLUMNS[0]] = e1
        rec[ESSAY_COLUMNS[1]] = e2
        rec["kalkulasi"] = kalk
        rec["kategori"] = kat
        records.append(rec)
    return records


def get_sample_dataframe() -> pd.DataFrame:
    return pd.DataFrame(get_sample_records())


def generate_template_excel_bytes() -> bytes:
    """Menghasilkan file template Excel (.xlsx) resmi dengan sheet Data_Survei dan Panduan_Pengisian."""
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter
    except ImportError as exc:
        raise RuntimeError(
            "Library 'openpyxl' belum terpasang untuk membuat template Excel. Jalankan: pip install openpyxl"
        ) from exc

    wb = Workbook()

    # --- Sheet 1: Data_Survei ---
    ws = wb.active
    ws.title = "Data_Survei"

    headers = ["name"] + LIKERT_QUESTIONS + ESSAY_COLUMNS + ["kalkulasi", "kategori"]
    ws.append(headers)

    header_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")

    for col_idx, text in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        col_letter = get_column_letter(col_idx)
        ws.column_dimensions[col_letter].width = min(max(len(text) + 4, 16), 38)

    ws.row_dimensions[1].height = 36

    # Contoh baris 1: lengkap dengan kalkulasi & kategori
    sample = get_sample_records()
    first = sample[0]
    ws.append([first[h] for h in headers])

    # Contoh baris 2: kalkulasi & kategori dikosongkan untuk menunjukkan fitur fallback otomatis
    second = sample[1].copy()
    second["kalkulasi"] = ""
    second["kategori"] = ""
    ws.append([second[h] for h in headers])

    # --- Sheet 2: Panduan_Pengisian ---
    ws_guide = wb.create_sheet(title="Panduan_Pengisian")
    guide_rows = [
        ["Komponen Kolom", "Aturan Penulisan", "Keterangan"],
        ["name", "Wajib diisi", "Nama siswa responden."],
        ["[Q][Likert] <teks pertanyaan>", "Gunakan prefix [Q][Likert] atau [Likert]", "Diisi angka skala 1 sampai 5 (1 = paling jelek/kurang, 5 = paling bagus). Jumlah pertanyaan bebas ditambah."],
        ["[Q][Essay] <teks pertanyaan>", "Gunakan prefix [Q][Essay] atau [Essay]", "Diisi jawaban esai/keluhan siswa untuk bahan analisis Word Cloud."],
        ["kalkulasi, kategori", "Opsional (boleh diisi atau dikosongkan)", "Jika sudah ada hasil kalkulasi & kategori, sistem memakai nilai tersebut. Jika dikosongkan, sistem otomatis menghitung dari nilai Likert."],
    ]
    for r_idx, row_vals in enumerate(guide_rows, start=1):
        ws_guide.append(row_vals)
        if r_idx == 1:
            for c_idx in range(1, 4):
                c = ws_guide.cell(row=1, column=c_idx)
                c.fill = header_fill
                c.font = header_font
                c.alignment = Alignment(horizontal="center", vertical="center")
    ws_guide.column_dimensions["A"].width = 30
    ws_guide.column_dimensions["B"].width = 36
    ws_guide.column_dimensions["C"].width = 75

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
