"""enforce one open conversation per contact

Revision ID: 71bc158566f6
Revises: e3ecdc10c142
Create Date: 2026-12-20 15:20:45.027035

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '71bc158566f6'
down_revision: Union[str, Sequence[str], None] = 'e3ecdc10c142'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_index(
        "uq_conversations_one_open_per_contact",
        "conversations",
        ["contact_id"],
        unique=True,
        postgresql_where=sa.text("status = 'OPEN'"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        "uq_conversations_one_open_per_contact",
        table_name="conversations",
    )
