"""Add pgvector extension and result_embeddings table for Phase 10 semantic RAG.

Revision ID: 20261225_0002
Revises: 20261225_0001
Create Date: 2026-12-25 01:00:00
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
from pgvector.sqlalchemy import Vector
import sqlalchemy as sa

revision: str = "20261225_0002"
down_revision: Union[str, Sequence[str], None] = "20261225_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        "result_embeddings",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("job_id", sa.BigInteger(), nullable=False),
        sa.Column("result_id", sa.BigInteger(), nullable=False),
        sa.Column("model_name", sa.String(length=80), nullable=False),
        sa.Column("document_text", sa.Text(), nullable=False),
        sa.Column("embedding", Vector(768), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["job_id"], ["scraping_jobs.id"], name="fk_result_embeddings_job_id_scraping_jobs", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["result_id"], ["scraped_results.id"], name="fk_result_embeddings_result_id_scraped_results", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_result_embeddings_user_id_users", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_result_embeddings"),
        sa.UniqueConstraint("result_id", name="uq_result_embeddings_result_id"),
    )
    op.create_index("ix_embeddings_user_result", "result_embeddings", ["user_id", "result_id"])


def downgrade() -> None:
    op.drop_index("ix_embeddings_user_result", table_name="result_embeddings")
    op.drop_table("result_embeddings")
