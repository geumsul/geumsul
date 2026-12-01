"""add category to menus

메뉴 분류 컬럼 추가 (이슈 #57).

- menus.category: varchar(50), NULL 허용 (기존 메뉴는 NULL)
- 값 예시: 커피 / 논커피 / 디저트 — 카페마다 분류가 달라 enum 이 아닌 자유 입력

Revision ID: 279cb109eafe
Revises: 071d03741276
Create Date: 2026-12-01 18:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '279cb109eafe'
down_revision: Union[str, Sequence[str], None] = '071d03741276'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('menus', sa.Column('category', sa.String(length=50), nullable=True))


def downgrade() -> None:
    op.drop_column('menus', 'category')