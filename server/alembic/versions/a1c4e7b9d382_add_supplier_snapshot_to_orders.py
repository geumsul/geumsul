"""add supplier snapshot to orders

발주 시점의 거래처를 발주에 저장한다 (이슈 #80).
지금까지는 발주 응답의 거래처를 "품목의 현재 거래처"로 계산해서, 품목의 거래처를 바꾸거나
거래처를 삭제하면 과거 발주의 거래처 표시도 바뀌었다.

orders
- supplier_id integer NULL, FK → suppliers.id ON DELETE SET NULL (index)
- supplier_name varchar NULL (발주 시점 거래처명 스냅샷, 거래처를 삭제해도 남음)

기존 발주 채우기
- 발주 안 품목들의 현재 거래처가 "모두 같은 1곳"이고 그 거래처가 같은 매장 거래처일 때만 채운다
- 거래처가 섞여 있거나(#65 이전 발주), 거래처 없는 품목이 있으면 둘 다 NULL

downgrade: 두 컬럼을 지운다 (저장된 거래처 스냅샷 손실)

Revision ID: a1c4e7b9d382
Revises: f3a8d2c6b571
Create Date: 2026-12-02 17:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1c4e7b9d382'
down_revision: Union[str, Sequence[str], None] = 'f3a8d2c6b571'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('orders', sa.Column('supplier_id', sa.Integer(), nullable=True))
    op.add_column('orders', sa.Column('supplier_name', sa.String(), nullable=True))
    op.create_index('ix_orders_supplier_id', 'orders', ['supplier_id'], unique=False)
    op.create_foreign_key(
        'fk_orders_supplier_id_suppliers', 'orders', 'suppliers',
        ['supplier_id'], ['id'], ondelete='SET NULL',
    )

    # 기존 발주 채우기: 품목들의 거래처가 하나로 같고(NULL 없음), 같은 매장 거래처일 때만
    op.execute(
        """
        UPDATE orders AS o
        SET supplier_id = s.id,
            supplier_name = s.name
        FROM (
            SELECT oi.order_id, MIN(p.supplier_id) AS supplier_id
            FROM order_items AS oi
            JOIN products AS p ON p.id = oi.product_id
            GROUP BY oi.order_id
            HAVING COUNT(p.supplier_id) = COUNT(*)
               AND COUNT(DISTINCT p.supplier_id) = 1
        ) AS one
        JOIN suppliers AS s ON s.id = one.supplier_id
        WHERE o.id = one.order_id
          AND s.store_id = o.store_id
        """
    )


def downgrade() -> None:
    op.drop_constraint('fk_orders_supplier_id_suppliers', 'orders', type_='foreignkey')
    op.drop_index('ix_orders_supplier_id', table_name='orders')
    op.drop_column('orders', 'supplier_name')
    op.drop_column('orders', 'supplier_id')