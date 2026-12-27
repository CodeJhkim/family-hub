"""google_calendar_sync

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-27 12:48:10.092124

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0003'
down_revision: Union[str, Sequence[str], None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('google_calendar_connections',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('calendar_id', sa.String(), nullable=False),
    sa.Column('member_id', sa.Integer(), nullable=False),
    sa.Column('last_checked_at', sa.DateTime(), nullable=True),
    sa.ForeignKeyConstraint(['member_id'], ['members.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('calendar_id')
    )
    op.create_table('google_event_links',
    sa.Column('remote_id', sa.String(), nullable=False),
    sa.Column('event_id', sa.Integer(), nullable=True),
    sa.Column('local_snapshot', sa.JSON(), nullable=True),
    sa.Column('remote_snapshot', sa.JSON(), nullable=True),
    sa.Column('issue', sa.String(), nullable=True),
    sa.ForeignKeyConstraint(['event_id'], ['events.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('remote_id'),
    sa.UniqueConstraint('event_id')
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('google_event_links')
    op.drop_table('google_calendar_connections')
