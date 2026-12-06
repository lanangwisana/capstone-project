from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy.orm import Session

from app.auth import (
    create_access_token,
    get_current_user,
    hash_password,
    require_admin,
    verify_password,
)
from app.database import get_db
from app.models import User

auth_router = APIRouter()
users_router = APIRouter()


class LoginRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "email": "admin@esalab.tech",
                "password": "ganti_password_admin",
            }
        }
    )

    email: EmailStr
    password: str = Field(..., min_length=4)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    role: str
    is_active: bool


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class UserCreateRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "name": "Ibu Siti (Guru BK)",
                "email": "siti.guru@esalab.tech",
                "password": "PasswordGuru123!",
                "role": "guru",
            }
        }
    )

    name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(..., min_length=6, max_length=128)
    role: Literal["admin", "guru"] = "guru"


class UserUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    role: Optional[Literal["admin", "guru"]] = None
    is_active: Optional[bool] = None
    password: Optional[str] = Field(default=None, min_length=6, max_length=128)


@auth_router.post(
    "/login",
    response_model=LoginResponse,
    summary="Login Admin / Guru",
    description="Masuk menggunakan email dan password untuk mendapatkan token JWT (Bearer).",
)
def login(req: LoginRequest, db: Session = Depends(get_db)):
    email_norm = req.email.lower().strip()
    user = db.query(User).filter(User.email == email_norm).first()
    if user is None or not verify_password(req.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email atau password salah.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Akun Anda sedang dinonaktifkan. Hubungi admin sekolah.",
        )

    token = create_access_token(user)
    return LoginResponse(access_token=token, user=UserOut.model_validate(user))


@auth_router.get(
    "/me",
    response_model=UserOut,
    summary="Profil Pengguna Aktif",
    description="Mengembalikan informasi akun yang sedang login berdasarkan token JWT.",
)
def get_me(current_user: User = Depends(get_current_user)):
    return UserOut.model_validate(current_user)


@users_router.get(
    "",
    response_model=List[UserOut],
    summary="Daftar Semua Akun (Khusus Admin)",
    description="Menampilkan seluruh akun admin dan guru yang terdaftar.",
)
def list_users(
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    users = db.query(User).order_by(User.id.asc()).all()
    return [UserOut.model_validate(u) for u in users]


@users_router.post(
    "",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    summary="Tambah Akun Guru / Admin (Khusus Admin)",
    description="Membuat akun baru dengan peran `guru` atau `admin`.",
)
def create_user(
    req: UserCreateRequest,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    email_norm = req.email.lower().strip()
    if db.query(User).filter(User.email == email_norm).first() is not None:
        raise HTTPException(status_code=400, detail=f"Email '{email_norm}' sudah terdaftar.")

    new_user = User(
        name=req.name.strip(),
        email=email_norm,
        password_hash=hash_password(req.password),
        role=req.role,
        is_active=True,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return UserOut.model_validate(new_user)


@users_router.patch(
    "/{user_id}",
    response_model=UserOut,
    summary="Ubah / Nonaktifkan Akun (Khusus Admin)",
    description="Memperbarui nama, peran, status aktif, atau mereset password akun.",
)
def update_user(
    user_id: int,
    req: UserUpdateRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=404, detail="Akun tidak ditemukan.")

    if user.id == admin_user.id and req.is_active is False:
        raise HTTPException(status_code=400, detail="Admin tidak dapat menonaktifkan akunnya sendiri.")

    if req.name is not None:
        user.name = req.name.strip()
    if req.role is not None:
        user.role = req.role
    if req.is_active is not None:
        user.is_active = req.is_active
    if req.password is not None:
        user.password_hash = hash_password(req.password)

    db.commit()
    db.refresh(user)
    return UserOut.model_validate(user)
