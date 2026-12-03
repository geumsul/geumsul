"""keep order_draft_item_logs when draft item is deleted

초안 재생성(#65 generate) 때 더 이상 부족하지 않은 품목은 초안에서 지운다.
order_draft_item_logs.item_id 가 ON DELETE CASCADE 라 사장님 수정 이력(AI 학습 데이터)까지
같이 지워지던 문제를 고친다 (PR #76 리뷰 5번).

- order_draft_item_logs.item_id: NOT NULL → NULL 허용
- FK: ON DELETE CASCADE → ON DELETE SET NULL
  (이력에 draft_id, product_id 가 있어서 어떤 초안·품목의 이력인지 계속 알 수 있다)

downgrade: item_id 가 NULL 인 이력은 되돌릴 곳이 없어 삭제한다 (데이터 손실)

Revision ID: f3a8d2c6b571
Revises: e5b9c1d7a204
Create Date: 2026-12-02 16:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f3a8d2c6b571'
down_revision: Union[str, Sequence[str], None] = 'e5b9c1d7a204'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 2ab0f0a8c57e 에서 이름 없이 만든 FK → PostgreSQL 기본 이름 <테이블>_<컬럼>_fkey
    op.drop_constraint('order_draft_item_logs_item_id_fkey', 'order_draft_item_logs', type_='foreignkey')
    op.alter_column('order_draft_item_logs', 'item_id', existing_type=sa.Integer(), nullable=True)
    op.create_foreign_key(
        'fk_order_draft_item_logs_item_id', 'order_draft_item_logs', 'order_draft_items',
        ['item_id'], ['id'], ondelete='SET NULL',
    )


def downgrade() -> None:
    op.drop_constraint('fk_order_draft_item_logs_item_id', 'order_draft_item_logs', type_='foreignkey')
    op.execute('DELETE FROM order_draft_item_logs WHERE item_id IS NULL')
    op.alter_column('order_draft_item_logs', 'item_id', existing_type=sa.Integer(), nullable=False)
    op.create_foreign_key(
        'order_draft_item_logs_item_id_fkey', 'order_draft_item_logs', 'order_draft_items',
        ['item_id'], ['id'], ondelete='CASCADE',
    )