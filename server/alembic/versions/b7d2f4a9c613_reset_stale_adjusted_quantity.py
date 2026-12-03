"""reset stale adjusted quantity on draft regeneration

초안 재생성 때 추천 수량이 바뀐 품목의 사장님 수정값을 초기화하기 위한 컬럼 (이슈 #78, A안).

order_draft_items
- adjusted_base_quantity numeric(12,3) NULL: 사장님이 수량을 고칠 때의 추천 수량
- previous_adjusted_quantity numeric(12,3) NULL: 재생성으로 초기화된 사장님 수정값 (화면 알림용)

order_draft_item_logs
- change_type varchar(20) NOT NULL DEFAULT 'OWNER_EDIT' + CHECK (OWNER_EDIT / REGENERATE_RESET)
  기존 이력은 전부 사장님 수정이라 OWNER_EDIT

기존 데이터 채우기
- 이미 고친 품목(adjusted_quantity 있음)의 adjusted_base_quantity
  = 그 품목의 마지막 수정 이력의 suggested_quantity, 이력이 없으면 지금 suggested_quantity

downgrade: 세 컬럼을 지운다 (REGENERATE_RESET 이력도 OWNER_EDIT 와 구분할 수 없게 됨)

Revision ID: b7d2f4a9c613
Revises: a1c4e7b9d382
Create Date: 2026-12-03 14:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b7d2f4a9c613'
down_revision: Union[str, Sequence[str], None] = 'a1c4e7b9d382'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CHANGE_TYPES = ("OWNER_EDIT", "REGENERATE_RESET")


def upgrade() -> None:
    # ---- order_draft_items ----
    op.add_column('order_draft_items', sa.Column('adjusted_base_quantity', sa.Numeric(12, 3), nullable=True))
    op.add_column('order_draft_items', sa.Column('previous_adjusted_quantity', sa.Numeric(12, 3), nullable=True))
    op.execute(
        """
        UPDATE order_draft_items AS i
        SET adjusted_base_quantity = COALESCE(
            (
                SELECT l.suggested_quantity
                FROM order_draft_item_logs AS l
                WHERE l.item_id = i.id
                ORDER BY l.id DESC
                LIMIT 1
            ),
            i.suggested_quantity
        )
        WHERE i.adjusted_quantity IS NOT NULL
        """
    )

    # ---- order_draft_item_logs ----
    op.add_column(
        'order_draft_item_logs',
        sa.Column('change_type', sa.String(length=20), server_default='OWNER_EDIT', nullable=False),
    )
    values = ", ".join(f"'{v}'" for v in CHANGE_TYPES)
    op.create_check_constraint(
        'draft_item_log_change_type', 'order_draft_item_logs', f"change_type IN ({values})"
    )


def downgrade() -> None:
    op.drop_constraint('draft_item_log_change_type', 'order_draft_item_logs', type_='check')
    op.drop_column('order_draft_item_logs', 'change_type')
    op.drop_column('order_draft_items', 'previous_adjusted_quantity')
    op.drop_column('order_draft_items', 'adjusted_base_quantity')
