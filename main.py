from contextlib import asynccontextmanager
import importlib.util
import os
import sys

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from app.auth import ensure_initial_admin
from app.auth_router import auth_router, users_router
from app.config import settings
from app.database import SessionLocal, get_db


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


@asynccontextmanager
async def lifespan(_: FastAPI):
    db = SessionLocal()
    try:
        ensure_initial_admin(db)
    except Exception as exc:
        # Tidak memblokir startup jika tabel belum dimigrasi saat pengecekan lokal
        print(f"[startup] Peringatan inisialisasi admin awal: {exc}")
    finally:
        db.close()
    yield


TAGS_METADATA = [
    {
        "name": "Gateway",
        "description": "Endpoint utama untuk mengecek status layanan, koneksi database, dan daftar modul aktif.",
    },
    {
        "name": "Autentikasi",
        "description": "Login Admin & Guru menggunakan email dan password untuk memperoleh token JWT.",
    },
    {
        "name": "Manajemen Pengguna (Admin)",
        "description": "Pengelolaan akun Guru dan Admin (khusus peran Admin).",
    },
    {
        "name": "Technostress & Word Cloud",
        "description": (
            "Upload file survei CSV/Excel sesuai template (`[Q][Likert]` dan `[Q][Essay]`) untuk pemetaan "
            "tingkat stres siswa, Scatter Plot nilai per pertanyaan (1-5), riwayat database, dan Word Cloud."
        ),
    },
    {
        "name": "Uji Kompetensi Keahlian (UKK)",
        "description": (
            "Pemetaan hasil nilai UKK SMK per tahun, klasifikasi rubrik kompetensi, "
            "statistik sebaran nilai, perbandingan antar paket soal, dan riwayat database."
        ),
    },
]

app = FastAPI(
    title="Dalina - Dashboard Analitik SMK Lugina",
    description=(
        "Backend API terpadu untuk dashboard pemetaan hasil evaluasi SMK Lugina.\n\n"
        "### Modul Aktif:\n"
        "- **Autentikasi & Pengguna** (`/api/auth/...`, `/api/users/...`)\n"
        "- **Technostress & Word Cloud** (`/api/technostress/...`)\n"
        "- **Uji Kompetensi Keahlian / UKK** (`/api/ukk/...`)\n\n"
        "Untuk endpoint yang menyimpan atau membaca data sekolah di database, silakan login lewat "
        "`POST /api/auth/login` lalu klik tombol **Authorize** di pojok kanan atas dengan memasukkan token JWT."
    ),
    version="2.0.0",
    openapi_tags=TAGS_METADATA,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get(
    "/",
    tags=["Gateway"],
    summary="Informasi Gateway",
    description="Menampilkan informasi dasar layanan serta daftar alamat modul analitik yang tersedia.",
)
def root_info():
    return {
        "service": "dalina-analytics-gateway",
        "docs": "/docs",
        "modules": {
            "auth": "/api/auth",
            "users": "/api/users",
            "technostress": "/api/technostress",
            "ukk": "/api/ukk",
        },
    }


@app.get(
    "/api/health",
    tags=["Gateway"],
    summary="Cek Status Gateway & Database",
    description="Memastikan layanan utama berjalan normal dan koneksi ke PostgreSQL aktif.",
)
def health_check(db: Session = Depends(get_db)):
    db_status = "connected"
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_status = "disconnected"

    return {
        "status": "ok" if db_status == "connected" else "degraded",
        "service": "dalina-analytics-gateway",
        "database": db_status,
        "modules": ["auth", "users", "technostress", "ukk"],
    }


app.include_router(auth_router, prefix="/api/auth", tags=["Autentikasi"])
app.include_router(users_router, prefix="/api/users", tags=["Manajemen Pengguna (Admin)"])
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


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
