"""add menu_aliases

POS 메뉴 이름(별칭) → 오더핏 메뉴 연결 테이블 (이슈 #174).
판매 업로드 때 메뉴명이 정확히 일치하지 않으면 별칭으로 찾는다. 사장님이 확인한 연결만 저장.

menu_aliases
- id, store_id(FK stores ON DELETE RESTRICT), menu_id(FK menus ON DELETE CASCADE)
- alias varchar(100): 사장님이 본 이름 그대로 (앞뒤 공백만 제거)
- alias_key varchar(100): 비교용 (앞뒤 공백 제거 + 소문자)
- created_at timestamptz DEFAULT now()
- unique (store_id, alias_key), index store_id, menu_id

downgrade: 테이블을 지운다 (저장한 별칭 손실)

Revision ID: 620d3987a4cf
Revises: e6a1c3f8b247
Create Date: 2026-12-11 12:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '620d3987a4cf'
down_revision: Union[str, Sequence[str], None] = 'e6a1c3f8b247'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'menu_aliases',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('store_id', sa.Integer(), nullable=False),
        sa.Column('menu_id', sa.Integer(), nullable=False),
        sa.Column('alias', sa.String(length=100), nullable=False),
        sa.Column('alias_key', sa.String(length=100), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['menu_id'], ['menus.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['store_id'], ['stores.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('store_id', 'alias_key', name='uq_menu_aliases_store_id_alias_key'),
    )
    op.create_index('ix_menu_aliases_id', 'menu_aliases', ['id'], unique=False)
    op.create_index('ix_menu_aliases_store_id', 'menu_aliases', ['store_id'], unique=False)
    op.create_index('ix_menu_aliases_menu_id', 'menu_aliases', ['menu_id'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_menu_aliases_menu_id', table_name='menu_aliases')
    op.drop_index('ix_menu_aliases_store_id', table_name='menu_aliases')
    op.drop_index('ix_menu_aliases_id', table_name='menu_aliases')
    op.drop_table('menu_aliases')
