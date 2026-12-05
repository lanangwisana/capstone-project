import base64
import os
import sys
from typing import Any, Dict, Optional

from fastapi import APIRouter, FastAPI, File, Form, HTTPException, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from src.pipeline import TechnostressPipeline
from src.template_builder import generate_template_excel_bytes, get_sample_dataframe

router = APIRouter()

app = FastAPI(
    title="Technostress Visual Analytics API",
    description=(
        "Backend API untuk memproses file survei CSV/Excel (skala Likert `[Q][Likert]` dan esai `[Q][Essay]`), "
        "pemetaan Scatter Plot nilai per pertanyaan, klasifikasi tingkat stres, dan generasi Word Cloud HD."
    ),
    version="2.0.0",
)

# Aktifkan CORS untuk Next.js (port 3000 dan lainnya)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _format_pipeline_response(
    pipeline: TechnostressPipeline,
    result: Dict[str, Any],
    max_words: int = 60,
    cloud_theme: str = "white",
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

    wordcloud_images = {}
    if summary.get("can_render_wordcloud", False):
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

    return {
        "success": True,
        "summary": summary,
        "students": chart_records,
        "question_analysis": question_analysis,
        "top_ngrams": top_ngrams,
        "wordclouds": wordcloud_images,
    }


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
        "- Sheet `Data_Survei`: header standar dengan prefix `[Q][Likert]` untuk pertanyaan skala 1-5 "
        "dan `[Q][Essay]` untuk pertanyaan esai, plus kolom opsional `kalkulasi` dan `kategori`.\n"
        "- Sheet `Panduan_Pengisian`: petunjuk singkat cara mengisi template."
    ),
    responses={
        200: {
            "description": "File Excel template siap unduh",
            "content": {
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": {}
            },
        },
        500: {"description": "Library openpyxl belum terpasang di server"},
    },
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
    description=(
        "Menjalankan pipeline pada dataset contoh 25 siswa (lengkap dengan 6 pertanyaan `[Q][Likert]`, "
        "2 kolom `[Q][Essay]`, `kalkulasi`, dan `kategori`) dan mengembalikan hasil analitik lengkap "
        "termasuk data Scatter Plot pertanyaan dan gambar Word Cloud."
    ),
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
    summary="Analisis File Survei Technostress (CSV / XLSX / XLS)",
    description=(
        "Mengunggah file survei berformat `.csv`, `.xlsx`, atau `.xls` sesuai template untuk dianalisis.\n\n"
        "**Aturan Prefix Kolom:**\n"
        "- `[Q][Likert]` / `[Likert]` / `[Q]`: Pertanyaan skala Likert `1-5` (`1` = paling jelek/kurang, `5` = paling bagus)\n"
        "- `[Q][Essay]` / `[Essay]`: Pertanyaan jawaban terbuka untuk Word Cloud\n"
        "- `kalkulasi` & `kategori`: Opsional. Jika terisi digunakan langsung; jika kosong dihitung otomatis (fallback) dari rata-rata Likert.\n\n"
        "**Output Utama:**\n"
        "- `summary`: ringkasan jumlah siswa per kategori stres & mode kalkulasi\n"
        "- `students`: skor stres dan jawaban Likert per siswa\n"
        "- `question_analysis`: data Scatter Plot (`scatter_points` & `scatter_aggregated` dengan sumbu X = nilai 1-5, sumbu Y = pertanyaan) serta urutan pertanyaan skor terendah (`lowest_questions`)\n"
        "- `top_ngrams` & `wordclouds`: Top 10 frasa dan gambar Word Cloud PNG Base64"
    ),
    responses={
        400: {"description": "Format file tidak didukung, file kosong, atau kolom template tidak ditemukan"},
    },
)
async def analyze_survey_file(
    file: UploadFile = File(..., description="File survei format .csv, .xlsx, atau .xls sesuai template"),
    ngram_mode: str = Form("both", description="Mode ekstraksi kata/frasa: 'both' | 'bigram' | 'unigram'"),
    cloud_theme: str = Form("white", description="Warna latar gambar Word Cloud: 'white' atau kode hex (mis. '#0f172a')"),
    max_words: int = Form(60, ge=10, le=150, description="Jumlah maksimum kata/frasa pada Word Cloud (10-150)"),
    custom_stopwords: Optional[str] = Form("", description="Kata tambahan yang diabaikan, pisahkan dengan koma (mis. 'sekolah,kelas')"),
):
    filename = file.filename or "survey.csv"
    if not filename.lower().endswith((".csv", ".xlsx", ".xls")):
        raise HTTPException(
            status_code=400,
            detail=f"Format file tidak didukung: {filename}. Gunakan file CSV, XLSX, atau XLS.",
        )

    stopwords_set = {
        s.strip().lower()
        for s in (custom_stopwords or "").split(",")
        if s.strip()
    }
    pipeline = TechnostressPipeline(additional_stopwords=stopwords_set)

    content = await file.read()
    result = pipeline.process_file(content, filename=filename, ngram_mode=ngram_mode)
    if not result.get("success", False):
        raise HTTPException(status_code=400, detail=result.get("error_message", "Gagal memproses file"))

    return _format_pipeline_response(pipeline, result, max_words=max_words, cloud_theme=cloud_theme)


app.include_router(router, prefix="/api", tags=["Technostress & Word Cloud"])

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("api:app", host="0.0.0.0", port=8000, reload=True)
