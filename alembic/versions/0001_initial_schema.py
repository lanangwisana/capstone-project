"""initial schema for users, uploads, technostress, and ukk

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-06 08:50:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    json_type = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")

    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=160), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False, server_default="guru"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_users_id", "users", ["id"])
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "uploads",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("module", sa.String(length=40), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("source_type", sa.String(length=30), nullable=False, server_default="file"),
        sa.Column("uploaded_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("total_records", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("summary_json", json_type, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_uploads_id", "uploads", ["id"])
    op.create_index("ix_uploads_module", "uploads", ["module"])
    op.create_index("ix_uploads_uploaded_by", "uploads", ["uploaded_by"])
    op.create_index("ix_uploads_created_at", "uploads", ["created_at"])

    op.create_table(
        "technostress_responses",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("upload_id", sa.Integer(), sa.ForeignKey("uploads.id", ondelete="CASCADE"), nullable=False),
        sa.Column("respondent_code", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("post_date", sa.String(length=60), nullable=False),
        sa.Column("kalkulasi", sa.Float(), nullable=True),
        sa.Column("kalkulasi_source", sa.String(length=30), nullable=False, server_default="file"),
        sa.Column("rounded_scale", sa.Integer(), nullable=True),
        sa.Column("kategori", sa.String(length=40), nullable=False),
        sa.Column("avg_likert", sa.Float(), nullable=True),
        sa.Column("essay_text", sa.Text(), nullable=False, server_default=""),
    )
    op.create_index("ix_technostress_responses_id", "technostress_responses", ["id"])
    op.create_index("ix_technostress_responses_upload_id", "technostress_responses", ["upload_id"])

    op.create_table(
        "technostress_answers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "response_id",
            sa.Integer(),
            sa.ForeignKey("technostress_responses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("question_index", sa.Integer(), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("likert_value", sa.Float(), nullable=False),
    )
    op.create_index("ix_technostress_answers_id", "technostress_answers", ["id"])
    op.create_index("ix_technostress_answers_response_id", "technostress_answers", ["response_id"])

    op.create_table(
        "ukk_results",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("upload_id", sa.Integer(), sa.ForeignKey("uploads.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tahun", sa.Integer(), nullable=False),
        sa.Column("nama", sa.String(length=160), nullable=True),
        sa.Column("nilai", sa.Float(), nullable=False),
        sa.Column("paket", sa.String(length=100), nullable=True),
        sa.Column("kesimpulan", sa.String(length=50), nullable=False),
        sa.Column("sumber", sa.String(length=255), nullable=True),
    )
    op.create_index("ix_ukk_results_id", "ukk_results", ["id"])
    op.create_index("ix_ukk_results_upload_id", "ukk_results", ["upload_id"])
    op.create_index("ix_ukk_results_tahun", "ukk_results", ["tahun"])


def downgrade() -> None:
    op.drop_table("ukk_results")
    op.drop_table("technostress_answers")
    op.drop_table("technostress_responses")
    op.drop_table("uploads")
    op.drop_table("users")
