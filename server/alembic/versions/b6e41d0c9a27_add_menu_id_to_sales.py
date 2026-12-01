"""add menu_id to sales

판매를 메뉴 기준으로 저장하도록 sales.menu_id 추가 (이슈 #29).

- sales.menu_id: FK → menus.id (ON DELETE RESTRICT, 메뉴는 논리 삭제라 행이 남음), index
- sales.product_id: NOT NULL → NULL 허용
  새 업로드(메뉴 CSV)는 product_id 를 채우지 않는다.
  카페 전환 전 품목 기준 판매 행은 지우지 않고 그대로 둔다 (정리할지는 따로 결정).

downgrade: 메뉴 기준 판매 행(product_id 가 NULL)은 품목 기준으로 되돌릴 수 없어서 삭제한다 (데이터 손실).

Revision ID: b6e41d0c9a27
Revises: 7de57870f855
Create Date: 2026-12-01 18:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b6e41d0c9a27'
down_revision: Union[str, Sequence[str], None] = '7de57870f855'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('sales', sa.Column('menu_id', sa.Integer(), nullable=True))
    op.create_index(op.f('ix_sales_menu_id'), 'sales', ['menu_id'], unique=False)
    op.create_foreign_key(
        'fk_sales_menu_id_menus', 'sales', 'menus', ['menu_id'], ['id'], ondelete='RESTRICT'
    )
    op.alter_column('sales', 'product_id', existing_type=sa.Integer(), nullable=True)


def downgrade() -> None:
    op.execute('DELETE FROM sales WHERE product_id IS NULL')
    op.alter_column('sales', 'product_id', existing_type=sa.Integer(), nullable=False)
    op.drop_constraint('fk_sales_menu_id_menus', 'sales', type_='foreignkey')
    op.drop_index(op.f('ix_sales_menu_id'), table_name='sales')
    op.drop_column('sales', 'menu_id')