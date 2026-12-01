"""add menus and menu_recipes

카페 메뉴와 레시피(메뉴 1개당 재료 사용량) 테이블 추가 (이슈 #28).

- menus: 매장별 메뉴. 삭제는 is_active=false (논리 삭제)
  판매 중인 메뉴끼리만 이름 중복 금지 → 부분 유니크 인덱스 (WHERE is_active)
- menu_recipes: 메뉴-품목 연결 + 1개당 사용량 numeric(12,3)
  메뉴가 지워지면 레시피도 같이 삭제(CASCADE), 레시피에 쓰인 품목은 삭제 불가(RESTRICT)

Revision ID: 369a2ff64e42
Revises: d8b2bb64c1b7
Create Date: 2026-12-01 16:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '369a2ff64e42'
down_revision: Union[str, Sequence[str], None] = 'd8b2bb64c1b7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'menus',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('store_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('price', sa.Integer(), nullable=True),
        sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['store_id'], ['stores.id'], name='fk_menus_store_id_stores', ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_menus_id'), 'menus', ['id'], unique=False)
    op.create_index(op.f('ix_menus_store_id'), 'menus', ['store_id'], unique=False)
    op.create_index(
        'uq_menus_store_id_name_active',
        'menus',
        ['store_id', 'name'],
        unique=True,
        postgresql_where=sa.text('is_active'),
        sqlite_where=sa.text('is_active'),
    )

    op.create_table(
        'menu_recipes',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('menu_id', sa.Integer(), nullable=False),
        sa.Column('product_id', sa.Integer(), nullable=False),
        sa.Column('quantity', sa.Numeric(precision=12, scale=3), nullable=False),
        sa.ForeignKeyConstraint(['menu_id'], ['menus.id'], name='fk_menu_recipes_menu_id_menus', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['product_id'], ['products.id'], name='fk_menu_recipes_product_id_products', ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('menu_id', 'product_id', name='uq_menu_recipes_menu_id_product_id'),
    )
    op.create_index(op.f('ix_menu_recipes_id'), 'menu_recipes', ['id'], unique=False)
    op.create_index(op.f('ix_menu_recipes_menu_id'), 'menu_recipes', ['menu_id'], unique=False)
    op.create_index(op.f('ix_menu_recipes_product_id'), 'menu_recipes', ['product_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_menu_recipes_product_id'), table_name='menu_recipes')
    op.drop_index(op.f('ix_menu_recipes_menu_id'), table_name='menu_recipes')
    op.drop_index(op.f('ix_menu_recipes_id'), table_name='menu_recipes')
    op.drop_table('menu_recipes')
    op.drop_index('uq_menus_store_id_name_active', table_name='menus', postgresql_where=sa.text('is_active'))
    op.drop_index(op.f('ix_menus_store_id'), table_name='menus')
    op.drop_index(op.f('ix_menus_id'), table_name='menus')
    op.drop_table('menus')