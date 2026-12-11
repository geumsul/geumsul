"""add store_events

매장 일정(단체 주문·행사·휴무) 테이블 (이슈 #141).
사장님이 미리 입력한 일정을 발주 초안 계산에 반영한다.

store_events
- id, store_id(FK stores ON DELETE RESTRICT), event_date date
- event_type varchar(20) + CHECK (GROUP_ORDER / EVENT / CLOSED)
- category varchar(50) NULL (메뉴 분류, 휴무는 NULL)
- quantity numeric(12,3) NULL (단체 주문 수량), multiplier numeric(6,3) NULL (행사 배율)
- memo varchar(200) NULL, created_at timestamptz DEFAULT now()
- index (store_id, event_date)

downgrade: 테이블을 지운다 (입력한 일정 손실)

Revision ID: e6a1c3f8b247
Revises: d4f9b2c6e815
Create Date: 2026-12-08 18:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e6a1c3f8b247'
down_revision: Union[str, Sequence[str], None] = 'd4f9b2c6e815'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

EVENT_TYPES = ("GROUP_ORDER", "EVENT", "CLOSED")


def upgrade() -> None:
    op.create_table(
        'store_events',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('store_id', sa.Integer(), nullable=False),
        sa.Column('event_date', sa.Date(), nullable=False),
        sa.Column(
            'event_type',
            sa.Enum(*EVENT_TYPES, name='store_event_type', native_enum=False, create_constraint=True, length=20),
            nullable=False,
        ),
        sa.Column('category', sa.String(length=50), nullable=True),
        sa.Column('quantity', sa.Numeric(12, 3), nullable=True),
        sa.Column('multiplier', sa.Numeric(6, 3), nullable=True),
        sa.Column('memo', sa.String(length=200), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['store_id'], ['stores.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_store_events_id', 'store_events', ['id'], unique=False)
    op.create_index('ix_store_events_store_id_event_date', 'store_events', ['store_id', 'event_date'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_store_events_store_id_event_date', table_name='store_events')
    op.drop_index('ix_store_events_id', table_name='store_events')
    op.drop_table('store_events')