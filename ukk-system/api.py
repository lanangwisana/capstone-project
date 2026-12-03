import os
import sys
from typing import Any, Dict, List, Optional

import pandas as pd
from fastapi import APIRouter, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from analyzer import (
    baca_tabel,
    bersihkan_dan_kategorikan,
    data_contoh,
    hitung_analitik_json,
    proses_otomatis,
)

router = APIRouter()

app = FastAPI(
    title="UKK Competency Analytics API",
    description="Backend API untuk pemetaan hasil Ujian Kompetensi Keahlian (UKK) SMK: ringkasan tren, rubrik kategori, distribusi nilai, dan analisis paket soal.",
    version="1.0.0",
)

# Aktifkan CORS untuk Next.js (port 3000 dan lainnya)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class UkkAnalyzeRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "data": [
                    {"nama": "Ahmad Fauzan", "tahun": 2024, "nilai": 78.5, "paket": "Paket 1"},
                    {"nama": "Siti Aisyah", "tahun": 2024, "nilai": 92.0, "paket": "Paket 2"},
                    {"nama": "Rizky Ramadhan", "tahun": 2026, "nilai": 86.0, "paket": "Paket 1"},
                    {"nama": "Nadia Putri", "tahun": 2026, "nilai": 58.0, "paket": "Paket 2"},
                ],
                "tahun_manual": 2026,
                "tahun_filter": [2024, 2026],
                "source_name": "rekap_ukk_smk_lugina",
            }
        }
    )

    data: List[Dict[str, Any]] = Field(..., description="Array objek data siswa (memuat kolom nilai/rentang, tahun/tanggal, opsional nama & paket)")
    tahun_manual: Optional[int] = Field(default=None, ge=1990, le=2100, description="Tahun fallback jika di dalam data tidak ada kolom tahun/tanggal")
    tahun_filter: Optional[List[int]] = Field(default=None, description="Opsional daftar tahun yang ingin difilter (mis. [2024, 2026])")
    source_name: str = Field(default="json_payload", description="Label nama sumber data")


AnalyzeRequest = UkkAnalyzeRequest


@router.get(
    "/health",
    summary="Cek Status Modul UKK",
    description="Memastikan layanan analitik Ujian Kompetensi Keahlian (UKK) aktif.",
)
def health_check():
    return {"status": "ok", "service": "ukk-analytics-api"}


@router.get(
    "/sample",
    summary="Ambil Hasil Pemetaan Data Contoh UKK",
    description="Menghasilkan data contoh multi-tahun (2022, 2024, 2026 sebanyak 600 siswa) lengkap dengan array `data` (siap dikirim ke `/analyze`), ringkasan, proporsi rubrik, kuartil distribusi, dan analisis paket soal.",
)
def get_sample_analysis():
    raw_df = data_contoh()
    df_sample = bersihkan_dan_kategorikan(raw_df)
    return {
        "success": True,
        "source": "sample",
        "data": raw_df.to_dict(orient="records"),
        **hitung_analitik_json(df_sample),
    }


@router.post(
    "/analyze",
    summary="Analisis Nilai UKK dari Data JSON",
    description=(
        "Memproses daftar nilai siswa format JSON dan mengembalikan:\n"
        "- `summary_by_year`: jumlah siswa, rata-rata, median, min, maks, % kompeten, dan selisih tren antar tahun\n"
        "- `category_proportions`: proporsi 4 rubrik (`Belum Kompeten`, `Cukup Kompeten`, `Kompeten`, `Sangat Kompeten`)\n"
        "- `distribution_stats`: nilai kuartil (`min`, `q1`, `median`, `q3`, `max`) untuk box plot\n"
        "- `paket_analysis`: rata-rata & komposisi predikat per paket soal\n"
        "- `students`: daftar seluruh data siswa yang sudah dikategorikan"
    ),
    responses={
        400: {"description": "Payload kosong atau tidak ditemukan nilai valid (0-100) dengan tahun valid"},
    },
)
def analyze_json(req: UkkAnalyzeRequest):
    if not req.data:
        raise HTTPException(status_code=400, detail="Payload 'data' tidak boleh kosong.")

    raw = pd.DataFrame(req.data)
    raw.columns = [str(c).strip() for c in raw.columns]
    processed = proses_otomatis(raw, filename=req.source_name, tahun_manual=req.tahun_manual)
    clean_df = bersihkan_dan_kategorikan(processed, tahun_filter=req.tahun_filter)

    if clean_df.empty:
        raise HTTPException(
            status_code=400,
            detail="Tidak ada nilai valid (0-100) dengan tahun yang valid dari data yang dikirim.",
        )

    return {
        "success": True,
        "source": req.source_name,
        **hitung_analitik_json(clean_df),
    }


@router.post(
    "/analyze/upload",
    summary="Analisis Nilai UKK dari Upload File CSV / Excel",
    description=(
        "Mengunggah satu atau banyak file nilai UKK (`.csv`, `.xlsx`, `.xls`) sekaligus.\n"
        "Sistem otomatis mendeteksi baris header, mengekstrak tahun dari nama file/kolom tanggal, "
        "dan mendukung nilai satu kolom maupun tersebar di kolom rentang (`91-100`, `75-90`, `61-74`, `<60`)."
    ),
    responses={
        400: {"description": "Format file tidak didukung, gagal dibaca, atau tidak ada nilai valid (0-100)"},
    },
)
async def analyze_upload(
    files: List[UploadFile] = File(..., description="Satu atau lebih file nilai (.csv, .xlsx, .xls)"),
    header_row: int = Form(-1, description="Posisi baris header (mulai dari 0). Isi -1 untuk deteksi otomatis"),
    tahun_manual: Optional[int] = Form(None, description="Tahun fallback jika tidak terdeteksi di nama file atau kolom"),
    tahun_filter: Optional[str] = Form(None, description="Filter tahun dipisah koma, misal: '2022,2024,2026'"),
):
    if not files:
        raise HTTPException(status_code=400, detail="Minimal satu file CSV atau Excel harus diunggah.")

    frames = []
    for f in files:
        filename = f.filename or "uploaded_file.csv"
        if not filename.lower().endswith((".csv", ".xlsx", ".xls")):
            raise HTTPException(status_code=400, detail=f"Format file tidak didukung: {filename}. Gunakan CSV atau Excel.")

        content = await f.read()
        try:
            raw = baca_tabel(content, filename=filename, header_row=header_row)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Gagal membaca file '{filename}': {exc}") from exc

        frames.append(proses_otomatis(raw, filename=filename, tahun_manual=tahun_manual))

    combined = pd.concat(frames, ignore_index=True)

    parsed_filter: Optional[List[int]] = None
    if tahun_filter:
        try:
            parsed_filter = [int(t.strip()) for t in tahun_filter.split(",") if t.strip()]
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Format 'tahun_filter' harus angka dipisah koma, mis. '2022,2024'.") from exc

    clean_df = bersihkan_dan_kategorikan(combined, tahun_filter=parsed_filter)
    if clean_df.empty:
        raise HTTPException(
            status_code=400,
            detail="Tidak ada nilai valid (0-100) atau tahun valid yang ditemukan pada file yang diunggah.",
        )

    return {
        "success": True,
        "files_processed": [f.filename for f in files],
        **hitung_analitik_json(clean_df),
    }


app.include_router(router, prefix="/api", tags=["Uji Kompetensi Keahlian (UKK)"])

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("api:app", host="0.0.0.0", port=8001, reload=True)
