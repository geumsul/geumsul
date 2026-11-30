"""quantity columns to numeric 12 3

수량 컬럼 12개를 Integer → numeric(12,3) 으로 변경 (이슈 #34).
autogenerate 결과(alter_column 12개, drop 없음)를 검토한 뒤 USING 절과 주석만 추가했다.

Revision ID: 5371f5788c17
Revises: 0bc5cb6c37a0
Create Date: 2026-11-30 07:33:54.300878

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '5371f5788c17'
down_revision: Union[str, Sequence[str], None] = '0bc5cb6c37a0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

QUANTITY = sa.Numeric(precision=12, scale=3)

# (테이블, 컬럼, nullable)
COLUMNS = [
    ('inventory', 'quantity', False),
    ('inventory_logs', 'amount', False),
    ('inventory_logs', 'after_quantity', False),
    ('order_draft_item_logs', 'suggested_quantity', False),
    ('order_draft_item_logs', 'before_quantity', False),
    ('order_draft_item_logs', 'after_quantity', False),
    ('order_draft_items', 'suggested_quantity', False),
    ('order_draft_items', 'adjusted_quantity', True),
    ('order_items', 'quantity', False),
    ('products', 'safety_stock', True),
    ('sales', 'quantity', False),
    ('suppliers', 'min_order_quantity', True),
]


def upgrade() -> None:
    """Integer → numeric(12,3). 정수 값은 그대로 보존된다 (10 → 10.000)."""
    for table, column, nullable in COLUMNS:
        op.alter_column(
            table, column,
            existing_type=sa.INTEGER(),
            type_=QUANTITY,
            existing_nullable=nullable,
            postgresql_using=f'{column}::numeric(12,3)',
        )


def downgrade() -> None:
    """numeric(12,3) → Integer.

    ⚠️ 데이터 손실 주의: 소수점 아래 값은 반올림되어 사라진다. (2.5 → 3, 1.4 → 1)
       되돌린 뒤 다시 upgrade 해도 원래 소수 값은 복구되지 않는다.
       공용 DB 에서 downgrade 하기 전에는 반드시 백업할 것.
    """
    for table, column, nullable in reversed(COLUMNS):
        op.alter_column(
            table, column,
            existing_type=QUANTITY,
            type_=sa.INTEGER(),
            existing_nullable=nullable,
            postgresql_using=f'round({column})::integer',
        )
