import os
import sys
import json
import base64
from typing import Any, List, Optional, Dict
from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from src.pipeline import TechnostressPipeline

router = APIRouter()

app = FastAPI(
    title="Technostress Visual Analytics API",
    description="Backend API untuk memproses data survei Likert & Esai, klasifikasi tingkat stres, dan generasi Word Cloud HD.",
    version="1.0.0"
)

# Aktifkan CORS untuk Next.js (port 3000 dan lainnya)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class TechnostressAnalyzeRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "data": [
                    {
                        "id": "RES-001",
                        "name": "Aditya Pratama",
                        "post_date": "2026-10-22 08:30:00",
                        "kalkulasi": 4.3,
                        "kategori": "Stress tinggi",
                        "essay_1": "Sistem sering error saat jam sibuk dan aplikasi lemot membuat saya sangat lelah",
                        "essay_2": "Notifikasi tugas masuk terus di malam hari bikin waktu istirahat terganggu",
                    },
                    {
                        "id": "RES-002",
                        "name": "Budi Santoso",
                        "post_date": "2026-10-22 08:35:00",
                        "kalkulasi": 1.3,
                        "kategori": "Stress rendah",
                        "essay_1": "Tidak ada kendala berarti, aplikasi pembelajaran berjalan lancar dan mudah digunakan",
                        "essay_2": "Fitur materi digital sangat membantu belajar mandiri di rumah",
                    },
                ],
                "ngram_mode": "both",
                "cloud_theme": "white",
                "max_words": 60,
                "custom_stopwords": ["sekolah"],
            }
        }
    )

    data: Any = Field(..., description="Array objek responden atau objek dengan key 'data' (memuat id, name, post_date, kalkulasi, kategori, serta kolom essay)")
    ngram_mode: str = Field(default="both", description="Mode ekstraksi kata/frasa: 'both' | 'bigram' | 'unigram'")
    cloud_theme: str = Field(default="white", description="Warna latar gambar Word Cloud: 'white' atau kode hex (mis. '#0f172a')")
    max_words: int = Field(default=60, ge=10, le=150, description="Jumlah maksimum kata/frasa dalam Word Cloud (10-150)")
    custom_stopwords: Optional[List[str]] = Field(default_factory=list, description="Daftar kata tambahan yang ingin diabaikan dari Word Cloud")


AnalyzeRequest = TechnostressAnalyzeRequest


@router.get(
    "/health",
    summary="Cek Status Modul Technostress",
    description="Memastikan layanan analitik Technostress dan Word Cloud aktif.",
)
def health_check():
    return {"status": "ok", "service": "technostress-analytics-api"}


@router.get(
    "/sample",
    summary="Ambil Data Contoh Survei Technostress",
    description="Mengembalikan contoh data responden (25 siswa) dari `data/sample_payload.json` yang dapat langsung dikirim ke endpoint `/analyze`.",
    responses={
        404: {"description": "File sample_payload.json tidak ditemukan"},
    },
)
def get_sample_data():
    sample_path = os.path.join(BASE_DIR, "data", "sample_payload.json")
    if not os.path.exists(sample_path):
        raise HTTPException(status_code=404, detail="File sample_payload.json tidak ditemukan")
    with open(sample_path, "r", encoding="utf-8") as f:
        return json.load(f)


@router.post(
    "/analyze",
    summary="Analisis Survei Technostress & Buat Word Cloud",
    description=(
        "Memproses data survei siswa (skor `kalkulasi`, `kategori`, dan teks `essay_1..N`) menjadi:\n"
        "- Ringkasan jumlah responden per tingkat stres (`Tinggi`, `Sedang`, `Rendah`)\n"
        "- Daftar data siswa terproses untuk grafik\n"
        "- Top 10 kata/frasa paling sering muncul\n"
        "- Gambar Word Cloud format PNG Base64 per kategori"
    ),
    responses={
        200: {
            "description": "Hasil analisis Technostress dan Word Cloud berhasil dibuat",
            "content": {
                "application/json": {
                    "example": {
                        "success": True,
                        "summary": {
                            "total_records": 2,
                            "can_render_chart": True,
                            "can_render_wordcloud": True,
                            "stress_counts": {"Tinggi": 1, "Rendah": 1},
                        },
                        "students": [
                            {
                                "id": "RES-001",
                                "name": "Aditya Pratama",
                                "kalkulasi": 4.3,
                                "rounded_scale": 4,
                                "kategori": "Tinggi",
                            }
                        ],
                        "top_ngrams": {
                            "high": [{"Frasa": "error", "Frekuensi": 1}],
                            "low": [{"Frasa": "lancar", "Frekuensi": 1}],
                        },
                        "wordclouds": {
                            "Tinggi": "data:image/png;base64,...",
                            "Rendah": "data:image/png;base64,...",
                        },
                    }
                }
            },
        },
        400: {"description": "Payload JSON kosong atau format data tidak valid"},
    },
)
def analyze_survey(req: TechnostressAnalyzeRequest):
    stopwords_set = set(s.strip().lower() for s in (req.custom_stopwords or []) if s.strip())
    pipeline = TechnostressPipeline(additional_stopwords=stopwords_set)

    result = pipeline.process_json_payload(req.data, ngram_mode=req.ngram_mode)

    if not result.get("success", False):
        raise HTTPException(status_code=400, detail=result.get("error_message", "Gagal memproses data"))

    summary = result["summary"]
    processed_df = result["processed_df"]
    freqs = result["frequencies"]

    # Filter & format data siswa untuk chart
    display_cols = [c for c in ["id", "name", "post_date", "kalkulasi", "rounded_scale", "kategori", "essay_text"] if c in processed_df.columns]
    chart_df = processed_df[display_cols].copy()
    chart_records = chart_df.to_dict(orient="records")

    # Word clouds (Base64)
    wordcloud_images = {}
    if summary.get("can_render_wordcloud", False):
        for cat in ["Tinggi", "Rendah", "Sedang", "Semua"]:
            cat_freq = freqs.get(cat, {})
            if cat_freq:
                img_bytes = pipeline.wc_generator.generate_wordcloud_bytes(
                    frequencies=cat_freq,
                    category=cat,
                    max_words=req.max_words,
                    bg_color=req.cloud_theme
                )
                if img_bytes:
                    b64_str = base64.b64encode(img_bytes).decode("utf-8")
                    wordcloud_images[cat] = f"data:image/png;base64,{b64_str}"
                else:
                    wordcloud_images[cat] = None
            else:
                wordcloud_images[cat] = None

    # Top n-grams (Frasa)
    top_high = []
    top_low = []
    if freqs.get("Tinggi"):
        top_high = pipeline.wc_generator.get_top_ngrams_df(freqs["Tinggi"], top_n=10).to_dict(orient="records")
    if freqs.get("Rendah"):
        top_low = pipeline.wc_generator.get_top_ngrams_df(freqs["Rendah"], top_n=10).to_dict(orient="records")

    return {
        "success": True,
        "summary": summary,
        "students": chart_records,
        "top_ngrams": {
            "high": top_high,
            "low": top_low
        },
        "wordclouds": wordcloud_images
    }


app.include_router(router, prefix="/api", tags=["Technostress & Word Cloud"])

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("api:app", host="0.0.0.0", port=8000, reload=True)
