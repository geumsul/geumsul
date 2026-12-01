"""add is_active to products

품목 논리 삭제 (이슈 #41).

- products.is_active boolean NOT NULL DEFAULT true
  기존 품목은 모두 true (server_default 로 채워짐)
- DELETE /products/{id} 는 이제 is_active=false 로 바꾸기만 한다
  (재고·판매·발주 이력이 FK 로 품목을 가리켜서 물리 삭제하면 FK 위반 500)

Revision ID: d2f8a6c4e913
Revises: c7a3e9f2b15d
Create Date: 2026-12-01 22:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd2f8a6c4e913'
down_revision: Union[str, Sequence[str], None] = 'c7a3e9f2b15d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'products',
        sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    )


def downgrade() -> None:
    # 주의: 논리 삭제된 품목(is_active=false)도 다시 목록에 보이게 된다
    op.drop_column('products', 'is_active')