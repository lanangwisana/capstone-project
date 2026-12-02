import importlib.util
import os
import sys

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))


def load_module_router(module_name: str, folder_name: str, file_name: str = "api.py"):
    """Memuat APIRouter dari subfolder modul tanpa bentrok nama file/import."""
    folder_path = os.path.join(ROOT_DIR, folder_name)
    file_path = os.path.join(folder_path, file_name)
    if folder_path not in sys.path:
        sys.path.insert(0, folder_path)

    spec = importlib.util.spec_from_file_location(module_name, file_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Tidak dapat memuat modul dari {file_path}")

    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module.router


technostress_router = load_module_router("technostress_api", "technostress-wordcloud-system")
ukk_router = load_module_router("ukk_api", "ukk-system")

app = FastAPI(
    title="LUGINALITIK - Sistem Analitik Terpadu SMK Lugina",
    description=(
        "Backend API terpadu untuk pemetaan hasil evaluasi SMK Lugina: "
        "Technostress & Word Cloud, Uji Kompetensi Keahlian (UKK), serta modul berikutnya."
    ),
    version="1.0.0",
)

# Aktifkan CORS untuk frontend (Next.js, dll.)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def root_info():
    return {
        "service": "luginalitik-analytics-gateway",
        "docs": "/docs",
        "modules": {
            "technostress": "/api/technostress",
            "ukk": "/api/ukk",
        },
    }


@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "service": "luginalitik-analytics-gateway",
        "modules": ["technostress", "ukk"],
    }


app.include_router(
    technostress_router,
    prefix="/api/technostress",
    tags=["Technostress & Word Cloud"],
)
app.include_router(
    ukk_router,
    prefix="/api/ukk",
    tags=["Uji Kompetensi Keahlian (UKK)"],
)

# Nanti jika modul UI/UX sudah dibuat, cukup tambahkan seperti ini:
# uiux_router = load_module_router("uiux_api", "uiux-system")
# app.include_router(uiux_router, prefix="/api/uiux", tags=["Asesmen UI/UX"])


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
