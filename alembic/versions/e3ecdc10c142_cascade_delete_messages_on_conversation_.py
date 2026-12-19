"""cascade delete messages on conversation delete

Revision ID: e3ecdc10c142
Revises: eecb64b916e3
Create Date: 2026-12-19 17:19:57.765154

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'e3ecdc10c142'
down_revision: Union[str, Sequence[str], None] = 'eecb64b916e3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_constraint(
        "messages_conversation_id_fkey", "messages", type_="foreignkey"
    )
    op.create_foreign_key(
        "messages_conversation_id_fkey",
        "messages",
        "conversations",
        ["conversation_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(
        "messages_conversation_id_fkey", "messages", type_="foreignkey"
    )
    op.create_foreign_key(
        "messages_conversation_id_fkey",
        "messages",
        "conversations",
        ["conversation_id"],
        ["id"],
    )
