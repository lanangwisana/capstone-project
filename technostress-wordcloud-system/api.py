import base64
import os
import sys
from typing import Any, Dict, List, Optional

import numpy as np
from fastapi import APIRouter, Depends, FastAPI, File, Form, HTTPException, Query, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session, joinedload

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(BASE_DIR)
for p in (BASE_DIR, ROOT_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.auth import get_current_user
from app.database import get_db
from app.models import TechnostressAnswer, TechnostressResponse, Upload, User
from src.pipeline import TechnostressPipeline
from src.template_builder import generate_template_excel_bytes, get_sample_dataframe

router = APIRouter()

app = FastAPI(
    title="Technostress Visual Analytics API",
    description=(
        "Backend API untuk memproses file survei CSV/Excel (skala Likert `[Q][Likert]` dan esai `[Q][Essay]`), "
        "menyimpan hasil ke PostgreSQL, pemetaan Scatter Plot nilai per pertanyaan, dan generasi Word Cloud HD."
    ),
    version="2.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _build_wordclouds_and_ngrams(
    pipeline: TechnostressPipeline,
    freqs: Dict[str, Dict[str, int]],
    can_render_wordcloud: bool,
    max_words: int = 60,
    cloud_theme: str = "white",
) -> Dict[str, Any]:
    wordcloud_images: Dict[str, Optional[str]] = {}
    if can_render_wordcloud:
        for cat in ["Tinggi", "Sedang", "Rendah", "Semua"]:
            cat_freq = freqs.get(cat, {})
            if cat_freq:
                img_bytes = pipeline.wc_generator.generate_wordcloud_bytes(
                    frequencies=cat_freq,
                    category=cat,
                    max_words=max_words,
                    bg_color=cloud_theme,
                )
                if img_bytes:
                    b64_str = base64.b64encode(img_bytes).decode("utf-8")
                    wordcloud_images[cat] = f"data:image/png;base64,{b64_str}"
                else:
                    wordcloud_images[cat] = None
            else:
                wordcloud_images[cat] = None

    top_ngrams = {
        key: (
            pipeline.wc_generator.get_top_ngrams_df(freqs[cat], top_n=10).to_dict(orient="records")
            if freqs.get(cat)
            else []
        )
        for key, cat in [("high", "Tinggi"), ("medium", "Sedang"), ("low", "Rendah")]
    }
    return {"wordclouds": wordcloud_images, "top_ngrams": top_ngrams}


def _format_pipeline_response(
    pipeline: TechnostressPipeline,
    result: Dict[str, Any],
    max_words: int = 60,
    cloud_theme: str = "white",
    upload_id: Optional[int] = None,
) -> Dict[str, Any]:
    summary = result["summary"]
    processed_df = result["processed_df"]
    freqs = result["frequencies"]
    question_analysis = result["question_analysis"]

    display_cols = [
        c
        for c in [
            "id",
            "name",
            "post_date",
            "kalkulasi",
            "kalkulasi_source",
            "rounded_scale",
            "kategori",
            "avg_likert",
            "likert_answers",
            "essay_text",
        ]
        if c in processed_df.columns
    ]
    chart_records = processed_df[display_cols].to_dict(orient="records")
    wc_data = _build_wordclouds_and_ngrams(
        pipeline,
        freqs,
        can_render_wordcloud=summary.get("can_render_wordcloud", False),
        max_words=max_words,
        cloud_theme=cloud_theme,
    )

    payload: Dict[str, Any] = {
        "success": True,
        "summary": summary,
        "students": chart_records,
        "question_analysis": question_analysis,
        "top_ngrams": wc_data["top_ngrams"],
        "wordclouds": wc_data["wordclouds"],
    }
    if upload_id is not None:
        payload["upload_id"] = upload_id
    return payload


def _save_technostress_upload(
    db: Session,
    user_id: int,
    filename: str,
    result: Dict[str, Any],
) -> Upload:
    summary = result["summary"]
    processed_df = result["processed_df"]
    questions_order = summary.get("likert_questions_found", [])
    q_index_map = {q: idx + 1 for idx, q in enumerate(questions_order)}

    upload = Upload(
        module="technostress",
        filename=filename,
        source_type="file",
        uploaded_by=user_id,
        total_records=int(summary.get("total_records", len(processed_df))),
        summary_json=summary,
    )
    db.add(upload)
    db.flush()

    for _, row in processed_df.iterrows():
        resp_obj = TechnostressResponse(
            upload_id=upload.id,
            respondent_code=str(row["id"]),
            name=str(row["name"]),
            post_date=str(row["post_date"]),
            kalkulasi=float(row["kalkulasi"]) if row["kalkulasi"] is not None and not np.isnan(row["kalkulasi"]) else None,
            kalkulasi_source=str(row.get("kalkulasi_source", "file")),
            rounded_scale=int(row["rounded_scale"]) if row["rounded_scale"] is not None and not np.isnan(row["rounded_scale"]) else None,
            kategori=str(row["kategori"]),
            avg_likert=float(row["avg_likert"]) if row["avg_likert"] is not None and not np.isnan(row["avg_likert"]) else None,
            essay_text=str(row.get("essay_text", "")),
        )
        db.add(resp_obj)
        db.flush()

        likert_answers = row.get("likert_answers") or {}
        for q_text, val in likert_answers.items():
            db.add(
                TechnostressAnswer(
                    response_id=resp_obj.id,
                    question_index=q_index_map.get(q_text, 0),
                    question=q_text,
                    likert_value=float(val),
                )
            )

    db.commit()
    db.refresh(upload)
    return upload


@router.get(
    "/health",
    summary="Cek Status Modul Technostress",
    description="Memastikan layanan analitik Technostress, Scatter Plot Likert, dan Word Cloud aktif.",
)
def health_check():
    return {"status": "ok", "service": "technostress-analytics-api"}


@router.get(
    "/template",
    summary="Unduh Template Excel Survei Technostress (.xlsx)",
    description=(
        "Mengunduh file template Excel resmi (`template_technostress.xlsx`) yang berisi:\n"
        "- Sheet `Data_Survei`: header standar `name`, prefix `[Q][Likert]` untuk skala 1-5, "
        "`[Q][Essay]` untuk esai, serta kolom opsional `kalkulasi` dan `kategori`.\n"
        "- Sheet `Panduan_Pengisian`: petunjuk pengisian."
    ),
)
def download_template():
    try:
        xlsx_bytes = generate_template_excel_bytes()
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="template_technostress.xlsx"'},
    )


@router.get(
    "/sample",
    summary="Ambil Hasil Analisis Data Contoh (25 Siswa)",
    description="Menjalankan pipeline pada dataset contoh 25 siswa tanpa menyimpan ke database.",
)
def get_sample_analysis():
    pipeline = TechnostressPipeline()
    df_sample = get_sample_dataframe()
    result = pipeline.process_dataframe(df_sample, ngram_mode="both")
    if not result.get("success", False):
        raise HTTPException(status_code=500, detail=result.get("error_message", "Gagal memproses data contoh"))
    return _format_pipeline_response(pipeline, result, max_words=60, cloud_theme="white")


@router.post(
    "/analyze",
    summary="Analisis File Survei Technostress & Simpan ke Database",
    description=(
        "Mengunggah file `.csv`, `.xlsx`, atau `.xls` sesuai template, menganalisis hasil, "
        "dan menyimpannya ke PostgreSQL (memerlukan login Admin/Guru)."
    ),
)
async def analyze_survey_file(
    file: UploadFile = File(..., description="File survei format .csv, .xlsx, atau .xls sesuai template"),
    ngram_mode: str = Form("both", description="Mode ekstraksi kata/frasa: 'both' | 'bigram' | 'unigram'"),
    cloud_theme: str = Form("white", description="Warna latar gambar Word Cloud: 'white' atau kode hex"),
    max_words: int = Form(60, ge=10, le=150, description="Jumlah maksimum kata/frasa pada Word Cloud (10-150)"),
    custom_stopwords: Optional[str] = Form("", description="Kata tambahan yang diabaikan, pisahkan dengan koma"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    filename = file.filename or "survey.csv"
    if not filename.lower().endswith((".csv", ".xlsx", ".xls")):
        raise HTTPException(
            status_code=400,
            detail=f"Format file tidak didukung: {filename}. Gunakan file CSV, XLSX, atau XLS.",
        )

    stopwords_set = {s.strip().lower() for s in (custom_stopwords or "").split(",") if s.strip()}
    pipeline = TechnostressPipeline(additional_stopwords=stopwords_set)

    content = await file.read()
    result = pipeline.process_file(content, filename=filename, ngram_mode=ngram_mode)
    if not result.get("success", False):
        raise HTTPException(status_code=400, detail=result.get("error_message", "Gagal memproses file"))

    upload = _save_technostress_upload(db, user_id=current_user.id, filename=filename, result=result)
    return _format_pipeline_response(
        pipeline,
        result,
        max_words=max_words,
        cloud_theme=cloud_theme,
        upload_id=upload.id,
    )


@router.get(
    "/uploads",
    summary="Riwayat Upload Technostress Sekolah",
    description="Menampilkan seluruh riwayat upload Technostress milik sekolah (dapat diakses oleh Admin maupun Guru).",
)
def list_uploads(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    uploads = (
        db.query(Upload)
        .options(joinedload(Upload.uploader))
        .filter(Upload.module == "technostress")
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
                "total_records": u.total_records,
                "summary": u.summary_json,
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
    summary="Buka Detail Hasil Upload Technostress",
    description=(
        "Mengambil data hasil analisis Technostress yang sudah tersimpan di database (tanpa menghitung ulang kalkulasi/kategori) "
        "serta membentuk ulang Word Cloud dari teks esai tersimpan."
    ),
)
def get_upload_detail(
    upload_id: int,
    ngram_mode: str = Query("both", description="Mode ekstraksi kata/frasa: 'both' | 'bigram' | 'unigram'"),
    cloud_theme: str = Query("white", description="Warna latar Word Cloud"),
    max_words: int = Query(60, ge=10, le=150),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    upload = (
        db.query(Upload)
        .options(joinedload(Upload.uploader))
        .filter(Upload.id == upload_id, Upload.module == "technostress")
        .first()
    )
    if upload is None:
        raise HTTPException(status_code=404, detail="Riwayat upload Technostress tidak ditemukan.")

    responses = (
        db.query(TechnostressResponse)
        .options(joinedload(TechnostressResponse.answers))
        .filter(TechnostressResponse.upload_id == upload_id)
        .order_by(TechnostressResponse.id.asc())
        .all()
    )

    pipeline = TechnostressPipeline()
    students: List[Dict[str, Any]] = []
    ngrams_by_cat: Dict[str, List[List[str]]] = {"Semua": [], "Tinggi": [], "Sedang": [], "Rendah": []}
    question_meta: Dict[str, int] = {}
    question_buckets: Dict[str, Dict[int, List[str]]] = {}
    question_vals: Dict[str, List[float]] = {}
    scatter_points: List[Dict[str, Any]] = []

    for r in responses:
        likert_map: Dict[str, float] = {}
        sorted_answers = sorted(r.answers, key=lambda a: a.question_index)
        for ans in sorted_answers:
            likert_map[ans.question] = ans.likert_value
            question_meta.setdefault(ans.question, ans.question_index)
            question_vals.setdefault(ans.question, []).append(ans.likert_value)
            bkt = question_buckets.setdefault(ans.question, {1: [], 2: [], 3: [], 4: [], 5: []})
            rounded_v = int(max(1, min(5, round(ans.likert_value))))
            bkt[rounded_v].append(r.name)
            scatter_points.append(
                {
                    "question_index": ans.question_index,
                    "question": ans.question,
                    "likert_value": ans.likert_value,
                    "student_id": r.respondent_code,
                    "student_name": r.name,
                    "kategori": r.kategori,
                }
            )

        if r.essay_text:
            tokens = pipeline.preprocessor.tokenize(r.essay_text)
            ngrams = pipeline.preprocessor.extract_ngrams(tokens, mode=ngram_mode)
            ngrams_by_cat["Semua"].append(ngrams)
            if r.kategori in ngrams_by_cat:
                ngrams_by_cat[r.kategori].append(ngrams)

        students.append(
            {
                "id": r.respondent_code,
                "name": r.name,
                "post_date": r.post_date,
                "kalkulasi": r.kalkulasi,
                "kalkulasi_source": r.kalkulasi_source,
                "rounded_scale": r.rounded_scale,
                "kategori": r.kategori,
                "avg_likert": r.avg_likert,
                "likert_answers": likert_map,
                "essay_text": r.essay_text,
            }
        )

    questions_stats: List[Dict[str, Any]] = []
    scatter_aggregated: List[Dict[str, Any]] = []
    for q_text, q_idx in sorted(question_meta.items(), key=lambda x: x[1]):
        vals = question_vals[q_text]
        total_q = len(vals)
        bkt = question_buckets[q_text]
        questions_stats.append(
            {
                "question_index": q_idx,
                "question": q_text,
                "average_score": round(float(np.mean(vals)), 2) if total_q else None,
                "min_score": round(float(min(vals)), 2) if total_q else None,
                "max_score": round(float(max(vals)), 2) if total_q else None,
                "total_responses": total_q,
                "distribution": {str(k): len(v) for k, v in bkt.items()},
            }
        )
        for likert_int in range(1, 6):
            names_list = bkt[likert_int]
            if names_list:
                scatter_aggregated.append(
                    {
                        "question_index": q_idx,
                        "question": q_text,
                        "likert_value": likert_int,
                        "count": len(names_list),
                        "percentage": round(len(names_list) / total_q * 100, 1) if total_q else 0.0,
                        "students": names_list,
                    }
                )

    lowest_questions = sorted(
        [q for q in questions_stats if q["average_score"] is not None],
        key=lambda x: x["average_score"],
    )

    freqs = {cat: pipeline.wc_generator.compute_frequencies(items) for cat, items in ngrams_by_cat.items()}
    wc_data = _build_wordclouds_and_ngrams(
        pipeline,
        freqs,
        can_render_wordcloud=upload.summary_json.get("can_render_wordcloud", False),
        max_words=max_words,
        cloud_theme=cloud_theme,
    )

    return {
        "success": True,
        "upload_id": upload.id,
        "filename": upload.filename,
        "created_at": upload.created_at.isoformat(),
        "uploaded_by": {
            "id": upload.uploader.id,
            "name": upload.uploader.name,
            "role": upload.uploader.role,
        }
        if upload.uploader
        else None,
        "summary": upload.summary_json,
        "students": students,
        "question_analysis": {
            "questions": questions_stats,
            "lowest_questions": lowest_questions,
            "scatter_points": scatter_points,
            "scatter_aggregated": scatter_aggregated,
        },
        "top_ngrams": wc_data["top_ngrams"],
        "wordclouds": wc_data["wordclouds"],
    }


@router.delete(
    "/uploads/{upload_id}",
    summary="Hapus Riwayat Upload Technostress",
    description="Menghapus riwayat upload beserta seluruh data jawabannya (Admin atau pengunggah terkait).",
)
def delete_upload(
    upload_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    upload = db.query(Upload).filter(Upload.id == upload_id, Upload.module == "technostress").first()
    if upload is None:
        raise HTTPException(status_code=404, detail="Riwayat upload Technostress tidak ditemukan.")

    if current_user.role != "admin" and upload.uploaded_by != current_user.id:
        raise HTTPException(status_code=403, detail="Anda tidak memiliki izin menghapus data ini.")

    db.delete(upload)
    db.commit()
    return {"success": True, "deleted_upload_id": upload_id}


app.include_router(router, prefix="/api", tags=["Technostress & Word Cloud"])

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("api:app", host="0.0.0.0", port=8000, reload=True)
