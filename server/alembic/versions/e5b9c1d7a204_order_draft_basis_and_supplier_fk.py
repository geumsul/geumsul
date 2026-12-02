"""order draft basis columns, explanation, products supplier FK, order cycle

예측 기반 발주 초안 생성 준비 (이슈 #65).

products
- order_cycle_days smallint NOT NULL DEFAULT 1 (발주주기, 일)
- supplier_id FK → suppliers.id ON DELETE SET NULL
  (먼저 없는 거래처·다른 매장 거래처를 가리키는 값은 NULL 로 정리)

order_draft_items
- forecast_qty, current_stock, incoming_qty, safety_stock numeric(12,3) 추가 (계산 근거)
- predict_reason(varchar) → explanation(jsonb) 로 교체
  기존 문자열은 {"factors": [{"feature": "note", "label": <문자열>, "effect": null}], "cold_start": false} 로 옮김

orders
- draft_id unique 제거 (승인 시 거래처별로 발주를 나누므로 초안 1개 → 발주 여러 건). 일반 index 는 유지

downgrade 주의
- explanation 은 첫 번째 factor 의 label 만 predict_reason 으로 되돌림
- 한 초안에 발주가 여러 건 있으면 orders.draft_id unique index 를 다시 만들 수 없어 실패함

Revision ID: e5b9c1d7a204
Revises: d2f8a6c4e913
Create Date: 2026-12-02 15:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'e5b9c1d7a204'
down_revision: Union[str, Sequence[str], None] = 'd2f8a6c4e913'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ---- products ----
    op.add_column(
        'products',
        sa.Column('order_cycle_days', sa.SmallInteger(), server_default=sa.text('1'), nullable=False),
    )
    # FK 를 걸기 전에 잘못된 거래처 참조를 정리 (없는 거래처, 다른 매장 거래처)
    op.execute(
        """
        UPDATE products AS p
        SET supplier_id = NULL
        WHERE p.supplier_id IS NOT NULL
          AND NOT EXISTS (
              SELECT 1 FROM suppliers AS s
              WHERE s.id = p.supplier_id AND s.store_id = p.store_id
          )
        """
    )
    op.create_foreign_key(
        'fk_products_supplier_id_suppliers', 'products', 'suppliers',
        ['supplier_id'], ['id'], ondelete='SET NULL',
    )

    # ---- order_draft_items ----
    op.add_column('order_draft_items', sa.Column('forecast_qty', sa.Numeric(12, 3), nullable=True))
    op.add_column('order_draft_items', sa.Column('current_stock', sa.Numeric(12, 3), nullable=True))
    op.add_column('order_draft_items', sa.Column('incoming_qty', sa.Numeric(12, 3), nullable=True))
    op.add_column('order_draft_items', sa.Column('safety_stock', sa.Numeric(12, 3), nullable=True))
    op.add_column('order_draft_items', sa.Column('explanation', postgresql.JSONB(), nullable=True))
    op.execute(
        """
        UPDATE order_draft_items
        SET explanation = jsonb_build_object(
            'factors', jsonb_build_array(
                jsonb_build_object('feature', 'note', 'label', predict_reason, 'effect', NULL)
            ),
            'cold_start', false
        )
        WHERE predict_reason IS NOT NULL
        """
    )
    op.drop_column('order_draft_items', 'predict_reason')

    # ---- orders ----
    op.drop_index('ix_orders_draft_id', table_name='orders')
    op.create_index('ix_orders_draft_id', 'orders', ['draft_id'], unique=False)


def downgrade() -> None:
    # ---- orders ----
    op.drop_index('ix_orders_draft_id', table_name='orders')
    op.create_index('ix_orders_draft_id', 'orders', ['draft_id'], unique=True)

    # ---- order_draft_items ----
    op.add_column('order_draft_items', sa.Column('predict_reason', sa.String(), nullable=True))
    op.execute(
        """
        UPDATE order_draft_items
        SET predict_reason = explanation -> 'factors' -> 0 ->> 'label'
        WHERE explanation IS NOT NULL
        """
    )
    op.drop_column('order_draft_items', 'explanation')
    op.drop_column('order_draft_items', 'safety_stock')
    op.drop_column('order_draft_items', 'incoming_qty')
    op.drop_column('order_draft_items', 'current_stock')
    op.drop_column('order_draft_items', 'forecast_qty')

    # ---- products ----
    op.drop_constraint('fk_products_supplier_id_suppliers', 'products', type_='foreignkey')
    op.drop_column('products', 'order_cycle_days')