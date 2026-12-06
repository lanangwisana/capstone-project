import os
from typing import List

from dotenv import load_dotenv

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(ROOT_DIR, ".env"))


class Settings:
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg2://dalina_user:dalina_dev_pass@localhost:5433/dalina_db",
    )
    JWT_SECRET: str = os.getenv("JWT_SECRET", "dev-only-secret-change-in-production-min-32-chars")
    JWT_ALGORITHM: str = os.getenv("JWT_ALGORITHM", "HS256")
    JWT_EXPIRE_MINUTES: int = int(os.getenv("JWT_EXPIRE_MINUTES", "1440"))

    CORS_ORIGINS_RAW: str = os.getenv("CORS_ORIGINS", "*")

    ADMIN_NAME: str = os.getenv("ADMIN_NAME", "Administrator SMK Lugina")
    ADMIN_EMAIL: str = os.getenv("ADMIN_EMAIL", "admin@esalab.tech")
    ADMIN_PASSWORD: str = os.getenv("ADMIN_PASSWORD", "AdminLugina123!")

    @property
    def cors_origins(self) -> List[str]:
        raw = self.CORS_ORIGINS_RAW.strip()
        if not raw or raw == "*":
            return ["*"]
        return [o.strip() for o in raw.split(",") if o.strip()]


settings = Settings()
