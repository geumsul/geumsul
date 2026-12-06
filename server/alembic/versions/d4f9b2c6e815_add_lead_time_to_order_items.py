"""add lead_time snapshot to order_items

발주 시점의 품목 리드타임을 발주 품목에 저장한다 (이슈 #121).
지금까지 입고 예정일(expected_arrival_date, #114)은 "품목의 현재 리드타임"으로 계산해서,
품목 리드타임을 바꾸면 과거 발주의 입고 예정일도 바뀌었다.

order_items
- lead_time integer NULL: 발주 시점 리드타임(일). 승인해서 발주를 만들 때 products.lead_time 을 복사

기존 발주는 채우지 않는다 (NULL → 응답에서 품목의 현재 리드타임 사용, 지금과 같은 동작)

downgrade: 컬럼을 지운다 (저장된 리드타임 손실)

Revision ID: d4f9b2c6e815
Revises: c3e8a1f5d927
Create Date: 2026-12-06 15:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd4f9b2c6e815'
down_revision: Union[str, Sequence[str], None] = 'c3e8a1f5d927'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('order_items', sa.Column('lead_time', sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column('order_items', 'lead_time')