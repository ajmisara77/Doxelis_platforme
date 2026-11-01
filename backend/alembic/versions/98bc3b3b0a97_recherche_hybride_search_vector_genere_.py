"""recherche hybride : search_vector genere et index

Revision ID: 98bc3b3b0a97
Revises: efdccee9a282
Create Date: 2026-11-01 14:24:54.097828

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '98bc3b3b0a97'
down_revision: Union[str, Sequence[str], None] = 'efdccee9a282'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1) colonne plein texte, calculée automatiquement à partir du contenu
    op.drop_column("document_chunks", "search_vector")
    op.add_column(
        "document_chunks",
        sa.Column(
            "search_vector",
            postgresql.TSVECTOR(),
            sa.Computed("to_tsvector('french', content)", persisted=True),
            nullable=True,
        ),
    )
    # 2) index plein texte (GIN)
    op.execute(
        "CREATE INDEX ix_document_chunks_search_vector "
        "ON document_chunks USING gin (search_vector)"
    )
    # 3) index vectoriel (HNSW, distance cosinus)
    op.execute(
        "CREATE INDEX ix_document_chunks_embedding_hnsw "
        "ON document_chunks USING hnsw (embedding vector_cosine_ops)"
    )
    # 4) accélère les jointures chunk -> document
    op.create_index("ix_document_chunks_document_id", "document_chunks", ["document_id"])


def downgrade() -> None:
    op.drop_index("ix_document_chunks_document_id", table_name="document_chunks")
    op.execute("DROP INDEX IF EXISTS ix_document_chunks_embedding_hnsw")
    op.execute("DROP INDEX IF EXISTS ix_document_chunks_search_vector")
    op.drop_column("document_chunks", "search_vector")
    op.add_column(
        "document_chunks",
        sa.Column("search_vector", postgresql.TSVECTOR(), nullable=True),
    )