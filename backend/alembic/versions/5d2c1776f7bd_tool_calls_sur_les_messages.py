"""tool_calls sur les messages

Revision ID: 5d2c1776f7bd
Revises: 98bc3b3b0a97
Create Date: 2026-12-13 14:43:32.166108

"""
from sqlalchemy.dialects import postgresql
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '5d2c1776f7bd'
down_revision: Union[str, Sequence[str], None] = '98bc3b3b0a97'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "chat_messages",
        sa.Column("tool_calls", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("chat_messages", "tool_calls")