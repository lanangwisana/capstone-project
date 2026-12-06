from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

JSONVariant = JSON().with_variant(JSONB(), "postgresql")


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    external_id: Mapped[Optional[str]] = mapped_column(String(100), unique=True, nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(160), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="guru")  # 'admin' | 'guru'
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    uploads: Mapped[List["Upload"]] = relationship("Upload", back_populates="uploader")


class Upload(Base):
    __tablename__ = "uploads"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    module: Mapped[str] = mapped_column(String(40), nullable=False, index=True)  # 'technostress' | 'ukk'
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    source_type: Mapped[str] = mapped_column(String(30), nullable=False, default="file")  # 'file' | 'json'
    uploaded_by: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    total_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    summary_json: Mapped[Dict[str, Any]] = mapped_column(JSONVariant, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now, index=True)

    uploader: Mapped[Optional["User"]] = relationship("User", back_populates="uploads")
    technostress_responses: Mapped[List["TechnostressResponse"]] = relationship(
        "TechnostressResponse", back_populates="upload", cascade="all, delete-orphan"
    )
    ukk_results: Mapped[List["UkkResult"]] = relationship(
        "UkkResult", back_populates="upload", cascade="all, delete-orphan"
    )


class TechnostressResponse(Base):
    __tablename__ = "technostress_responses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    upload_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("uploads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    respondent_code: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    post_date: Mapped[str] = mapped_column(String(60), nullable=False)
    kalkulasi: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    kalkulasi_source: Mapped[str] = mapped_column(String(30), nullable=False, default="file")
    rounded_scale: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    kategori: Mapped[str] = mapped_column(String(40), nullable=False)
    avg_likert: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    essay_text: Mapped[str] = mapped_column(Text, nullable=False, default="")

    upload: Mapped["Upload"] = relationship("Upload", back_populates="technostress_responses")
    answers: Mapped[List["TechnostressAnswer"]] = relationship(
        "TechnostressAnswer", back_populates="response", cascade="all, delete-orphan"
    )


class TechnostressAnswer(Base):
    __tablename__ = "technostress_answers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    response_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("technostress_responses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    question_index: Mapped[int] = mapped_column(Integer, nullable=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    likert_value: Mapped[float] = mapped_column(Float, nullable=False)

    response: Mapped["TechnostressResponse"] = relationship("TechnostressResponse", back_populates="answers")


class UkkResult(Base):
    __tablename__ = "ukk_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    upload_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("uploads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    tahun: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    nama: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    nilai: Mapped[float] = mapped_column(Float, nullable=False)
    paket: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    kesimpulan: Mapped[str] = mapped_column(String(50), nullable=False)
    sumber: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    upload: Mapped["Upload"] = relationship("Upload", back_populates="ukk_results")
