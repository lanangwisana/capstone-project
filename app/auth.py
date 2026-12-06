from datetime import datetime, timedelta, timezone
import secrets
from typing import Any, Dict, Optional

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import User

bearer_scheme = HTTPBearer(auto_error=False)

ALLOWED_TEACHER_ROLES = {"GURU", "ASESOR", "TRAINER"}


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(user: User, expires_minutes: Optional[int] = None) -> str:
    expire_delta = timedelta(minutes=expires_minutes or settings.JWT_EXPIRE_MINUTES)
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.id),
        "email": user.email,
        "name": user.name,
        "role": user.role,
        "iat": now,
        "exp": now + expire_delta,
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def _resolve_local_role(payload: Dict[str, Any]) -> str:
    """Memetakan role dari Becraft (ADMINISTRATOR, GURU, ASESOR, TRAINER, PESERTA) atau lokal ke 'admin'/'guru'."""
    is_admin = bool(payload.get("isAdministrator")) or bool(payload.get("isOrganizationAdmin"))
    raw_role = str(payload.get("role", "")).strip().upper()

    if is_admin or raw_role in {"ADMINISTRATOR", "ADMIN"}:
        return "admin"
    if raw_role in ALLOWED_TEACHER_ROLES:
        return "guru"
    if raw_role == "PESERTA":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Akses ditolak. Akun Peserta tidak memiliki akses ke layanan analitik.",
        )
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=f"Peran '{raw_role or 'tidak dikenal'}' tidak diizinkan mengakses layanan analitik.",
    )


def _sync_external_user(db: Session, sub: str, payload: Dict[str, Any]) -> User:
    """Mencari atau membuat/memperbarui akun lokal dari claims JWT yang dikirim BFF Next.js."""
    mapped_role = _resolve_local_role(payload)
    raw_email = str(payload.get("email", "")).strip().lower()
    if not raw_email:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Payload JWT eksternal harus menyertakan 'email'.",
        )

    display_name = str(payload.get("name", "")).strip() or raw_email.split("@")[0]

    user = db.query(User).filter(User.external_id == sub).first()
    if user is None:
        user = db.query(User).filter(User.email == raw_email).first()

    if user is None:
        user = User(
            external_id=sub,
            name=display_name,
            email=raw_email,
            # Akun eksternal login lewat Better Auth di Next.js, bukan password lokal
            password_hash=hash_password(secrets.token_urlsafe(24)),
            role=mapped_role,
            is_active=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user

    changed = False
    if user.external_id != sub:
        user.external_id = sub
        changed = True
    if user.name != display_name:
        user.name = display_name
        changed = True
    if user.role != mapped_role:
        user.role = mapped_role
        changed = True

    if changed:
        db.commit()
        db.refresh(user)

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Akun Anda sedang dinonaktifkan.",
        )
    return user


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token autentikasi diperlukan. Silakan login terlebih dahulu.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = credentials.credentials
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token tidak valid atau sudah kedaluwarsa.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    sub = str(payload.get("sub") or payload.get("id") or "").strip()
    if not sub:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token tidak memuat identitas pengguna (sub/id).",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Jika token lokal (/api/auth/login), sub berupa angka ID integer di tabel users
    if sub.isdigit():
        user = db.query(User).filter(User.id == int(sub)).first()
        if user is None or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Akun tidak ditemukan atau sudah dinonaktifkan.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return user

    # Jika token berasal dari BFF Next.js (CUID string, mis. 'cm4x9abc...')
    return _sync_external_user(db, sub=sub, payload=payload)


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Akses ditolak. Fitur ini hanya untuk admin.",
        )
    return current_user


def ensure_initial_admin(db: Session) -> None:
    """Membuat akun admin awal dari konfigurasi environment jika belum ada admin di database."""
    existing_admin = db.query(User).filter(User.role == "admin").first()
    if existing_admin is not None:
        return

    existing_email = db.query(User).filter(User.email == settings.ADMIN_EMAIL.lower().strip()).first()
    if existing_email is not None:
        return

    admin = User(
        name=settings.ADMIN_NAME,
        email=settings.ADMIN_EMAIL.lower().strip(),
        password_hash=hash_password(settings.ADMIN_PASSWORD),
        role="admin",
        is_active=True,
    )
    db.add(admin)
    db.commit()
