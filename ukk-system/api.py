import os
import sys
from typing import Any, Dict, List, Optional

import pandas as pd
from fastapi import APIRouter, Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session, joinedload

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(BASE_DIR)
for p in (BASE_DIR, ROOT_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

from analyzer import (
    baca_tabel,
    bersihkan_dan_kategorikan,
    data_contoh,
    hitung_analitik_json,
    proses_otomatis,
)
from app.auth import get_current_user
from app.database import get_db
from app.models import UkkResult, Upload, User

router = APIRouter()

app = FastAPI(
    title="UKK Competency Analytics API",
    description=(
        "Backend API untuk pemetaan hasil Ujian Kompetensi Keahlian (UKK) SMK: "
        "ringkasan tren, rubrik kategori, distribusi nilai, analisis paket soal, dan penyimpanan ke PostgreSQL."
    ),
    version="1.1.0",
)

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
    tahun_filter: Optional[List[int]] = Field(default=None, description="Opsional daftar tahun yang ingin difilter")
    source_name: str = Field(default="json_payload", description="Label nama sumber data")


AnalyzeRequest = UkkAnalyzeRequest


def _save_ukk_upload(
    db: Session,
    user_id: int,
    filename: str,
    source_type: str,
    analytics: Dict[str, Any],
) -> Upload:
    summary_payload = {
        "total_records": analytics["total_records"],
        "years": analytics["years"],
        "rubrik_colors": analytics["rubrik_colors"],
        "summary_by_year": analytics["summary_by_year"],
        "category_proportions": analytics["category_proportions"],
        "distribution_stats": analytics["distribution_stats"],
        "paket_analysis": analytics["paket_analysis"],
    }

    upload = Upload(
        module="ukk",
        filename=filename,
        source_type=source_type,
        uploaded_by=user_id,
        total_records=int(analytics["total_records"]),
        summary_json=summary_payload,
    )
    db.add(upload)
    db.flush()

    for row in analytics["students"]:
        db.add(
            UkkResult(
                upload_id=upload.id,
                tahun=int(row["tahun"]),
                nama=str(row["nama"]) if row.get("nama") is not None else None,
                nilai=float(row["nilai"]),
                paket=str(row["paket"]) if row.get("paket") is not None else None,
                kesimpulan=str(row["kesimpulan"]),
                sumber=str(row["sumber"]) if row.get("sumber") is not None else None,
            )
        )

    db.commit()
    db.refresh(upload)
    return upload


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
    description="Menghasilkan data contoh multi-tahun (2022, 2024, 2026) tanpa menyimpan ke database.",
)
def get_sample_analysis():
    df_sample = bersihkan_dan_kategorikan(data_contoh())
    return {
        "success": True,
        "source": "sample",
        **hitung_analitik_json(df_sample),
    }


@router.post(
    "/analyze",
    summary="Analisis Nilai UKK dari Data JSON & Simpan ke Database",
    description="Memproses daftar nilai siswa format JSON dan menyimpannya ke PostgreSQL (memerlukan login Admin/Guru).",
)
def analyze_json(
    req: UkkAnalyzeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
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

    analytics = hitung_analitik_json(clean_df)
    upload = _save_ukk_upload(
        db,
        user_id=current_user.id,
        filename=req.source_name,
        source_type="json",
        analytics=analytics,
    )
    return {
        "success": True,
        "upload_id": upload.id,
        "source": req.source_name,
        **analytics,
    }


@router.post(
    "/analyze/upload",
    summary="Analisis Nilai UKK dari Upload File CSV / Excel & Simpan ke Database",
    description=(
        "Mengunggah satu atau banyak file nilai UKK (`.csv`, `.xlsx`, `.xls`), memproses analitiknya, "
        "dan menyimpannya ke PostgreSQL (memerlukan login Admin/Guru)."
    ),
)
async def analyze_upload(
    files: List[UploadFile] = File(..., description="Satu atau lebih file nilai (.csv, .xlsx, .xls)"),
    header_row: int = Form(-1, description="Posisi baris header (mulai dari 0). Isi -1 untuk deteksi otomatis"),
    tahun_manual: Optional[int] = Form(None, description="Tahun fallback jika tidak terdeteksi di nama file atau kolom"),
    tahun_filter: Optional[str] = Form(None, description="Filter tahun dipisah koma, misal: '2022,2024,2026'"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not files:
        raise HTTPException(status_code=400, detail="Minimal satu file CSV atau Excel harus diunggah.")

    frames = []
    filenames = []
    for f in files:
        filename = f.filename or "uploaded_file.csv"
        filenames.append(filename)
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

    analytics = hitung_analitik_json(clean_df)
    upload = _save_ukk_upload(
        db,
        user_id=current_user.id,
        filename=", ".join(filenames),
        source_type="file",
        analytics=analytics,
    )
    return {
        "success": True,
        "upload_id": upload.id,
        "files_processed": filenames,
        **analytics,
    }


@router.get(
    "/uploads",
    summary="Riwayat Upload UKK Sekolah",
    description="Menampilkan seluruh riwayat upload data UKK milik sekolah (dapat diakses oleh Admin maupun Guru).",
)
def list_uploads(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    uploads = (
        db.query(Upload)
        .options(joinedload(Upload.uploader))
        .filter(Upload.module == "ukk")
        .order_by(Upload.created_at.desc())
        .all()
    )
    return {
        "success": True,
        "total": len(uploads),
        "uploads": [
            {
                "id": u.id,
                "filename": u.filename,
                "source_type": u.source_type,
                "total_records": u.total_records,
                "years": u.summary_json.get("years", []),
                "summary_by_year": u.summary_json.get("summary_by_year", []),
                "uploaded_by": {
                    "id": u.uploader.id,
                    "name": u.uploader.name,
                    "role": u.uploader.role,
                }
                if u.uploader
                else None,
                "created_at": u.created_at.isoformat(),
            }
            for u in uploads
        ],
    }


@router.get(
    "/uploads/{upload_id}",
    summary="Buka Detail Hasil Upload UKK",
    description="Mengambil hasil analitik dan daftar nilai UKK yang sudah tersimpan di database (tanpa menghitung ulang).",
)
def get_upload_detail(
    upload_id: int,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    upload = (
        db.query(Upload)
        .options(joinedload(Upload.uploader))
        .filter(Upload.id == upload_id, Upload.module == "ukk")
        .first()
    )
    if upload is None:
        raise HTTPException(status_code=404, detail="Riwayat upload UKK tidak ditemukan.")

    rows = (
        db.query(UkkResult)
        .filter(UkkResult.upload_id == upload_id)
        .order_by(UkkResult.id.asc())
        .all()
    )

    students = [
        {
            "tahun": r.tahun,
            "nama": r.nama,
            "nilai": r.nilai,
            "paket": r.paket,
            "sumber": r.sumber,
            "kesimpulan": r.kesimpulan,
        }
        for r in rows
    ]

    return {
        "success": True,
        "upload_id": upload.id,
        "filename": upload.filename,
        "source_type": upload.source_type,
        "created_at": upload.created_at.isoformat(),
        "uploaded_by": {
            "id": upload.uploader.id,
            "name": upload.uploader.name,
            "role": upload.uploader.role,
        }
        if upload.uploader
        else None,
        **upload.summary_json,
        "students": students,
    }


@router.delete(
    "/uploads/{upload_id}",
    summary="Hapus Riwayat Upload UKK",
    description="Menghapus riwayat upload UKK beserta seluruh baris nilainya (Admin atau pengunggah terkait).",
)
def delete_upload(
    upload_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    upload = db.query(Upload).filter(Upload.id == upload_id, Upload.module == "ukk").first()
    if upload is None:
        raise HTTPException(status_code=404, detail="Riwayat upload UKK tidak ditemukan.")

    if current_user.role != "admin" and upload.uploaded_by != current_user.id:
        raise HTTPException(status_code=403, detail="Anda tidak memiliki izin menghapus data ini.")

    db.delete(upload)
    db.commit()
    return {"success": True, "deleted_upload_id": upload_id}


app.include_router(router, prefix="/api", tags=["Uji Kompetensi Keahlian (UKK)"])

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("api:app", host="0.0.0.0", port=8001, reload=True)
