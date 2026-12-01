"""add unit, category, unit_price, pack_size to products

카페 품목 필드 추가 (이슈 #30).

- unit: 기존 자유 입력 varchar → g / ml / ea(개) 만 허용 (VARCHAR(10) + CHECK, native_enum=False)
  ⚠️ 기존 값 중 g / ml / ea / 개 가 아닌 것(kg, box, L 등)은 NULL 로 바뀐다.
     단위가 바뀌면 재고·안전재고 숫자도 같이 바뀌어야 해서 자동 환산하지 않는다.
- category: 원두/유제품/시럽/파우더/베이커리/일회용품/기타 (VARCHAR(20) + CHECK)
- unit_price: 단가(원), integer — 묶음 1개 가격
- pack_size: 묶음 1개에 든 기본 단위 수량, numeric(12,3)

[적용 전 확인 쿼리] NULL 로 바뀔 행이 몇 개인지 먼저 확인
    select unit, count(*) from products
    where unit is not null and lower(trim(unit)) not in ('g', 'ml', 'ea', '개')
    group by unit;

Revision ID: 071d03741276
Revises: 7de57870f855
Create Date: 2026-12-01 17:10:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '071d03741276'
down_revision: Union[str, Sequence[str], None] = '7de57870f855'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

UNITS = ('g', 'ml', 'ea')
CATEGORIES = ('bean', 'dairy', 'syrup', 'powder', 'bakery', 'supply', 'etc')


def _in_list(values: tuple[str, ...]) -> str:
    return ', '.join(f"'{v}'" for v in values)


def upgrade() -> None:
    # 1) unit: 기존 값 정리 → 길이 제한 → CHECK
    op.execute(
        """
        UPDATE products
        SET unit = CASE lower(trim(unit))
            WHEN 'g' THEN 'g'
            WHEN 'ml' THEN 'ml'
            WHEN 'ea' THEN 'ea'
            WHEN '개' THEN 'ea'
            ELSE NULL
        END
        WHERE unit IS NOT NULL
        """
    )
    op.alter_column(
        'products', 'unit',
        existing_type=sa.String(),
        type_=sa.String(length=10),
        existing_nullable=True,
    )
    op.create_check_constraint('product_unit', 'products', f"unit IN ({_in_list(UNITS)})")

    # 2) category
    op.add_column('products', sa.Column('category', sa.String(length=20), nullable=True))
    op.create_check_constraint('product_category', 'products', f"category IN ({_in_list(CATEGORIES)})")

    # 3) unit_price, pack_size
    op.add_column('products', sa.Column('unit_price', sa.Integer(), nullable=True))
    op.add_column('products', sa.Column('pack_size', sa.Numeric(precision=12, scale=3), nullable=True))


def downgrade() -> None:
    op.drop_column('products', 'pack_size')
    op.drop_column('products', 'unit_price')
    op.drop_constraint('product_category', 'products', type_='check')
    op.drop_column('products', 'category')
    op.drop_constraint('product_unit', 'products', type_='check')
    op.alter_column(
        'products', 'unit',
        existing_type=sa.String(length=10),
        type_=sa.String(),
        existing_nullable=True,
    )