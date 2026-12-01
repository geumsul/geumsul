"""add store_id foreign keys

매장 소유 테이블 8개의 store_id 에 FK → stores.id (ON DELETE RESTRICT) 추가 (이슈 #35).
autogenerate 결과(create_foreign_key 8개, drop 없음)를 검토한 뒤
제약 이름 지정(downgrade 용)과 고아 행 사전 확인을 추가했다.

RESTRICT: 데이터가 남아 있는 매장은 물리 삭제할 수 없다. (매장은 soft delete 예정)

[적용 전 확인 쿼리] 공용 DB(테스트 서버 AWS RDS)는 psql 등으로 먼저 실행해 볼 것 (조회만). 모두 0 이어야 한다.
    select 'products' as t, count(*) from products x where not exists (select 1 from stores s where s.id = x.store_id)
    union all select 'inventory', count(*) from inventory x where not exists (select 1 from stores s where s.id = x.store_id)
    union all select 'inventory_logs', count(*) from inventory_logs x where not exists (select 1 from stores s where s.id = x.store_id)
    union all select 'sales', count(*) from sales x where not exists (select 1 from stores s where s.id = x.store_id)
    union all select 'order_drafts', count(*) from order_drafts x where not exists (select 1 from stores s where s.id = x.store_id)
    union all select 'orders', count(*) from orders x where not exists (select 1 from stores s where s.id = x.store_id)
    union all select 'order_draft_item_logs', count(*) from order_draft_item_logs x where not exists (select 1 from stores s where s.id = x.store_id)
    union all select 'alerts', count(*) from alerts x where not exists (select 1 from stores s where s.id = x.store_id);

Revision ID: d8b2bb64c1b7
Revises: 5371f5788c17
Create Date: 2026-11-30 08:11:46.350845

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd8b2bb64c1b7'
down_revision: Union[str, Sequence[str], None] = '5371f5788c17'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = [
    'products',
    'inventory',
    'inventory_logs',
    'sales',
    'order_drafts',
    'orders',
    'order_draft_item_logs',
    'alerts',
]


def fk_name(table: str) -> str:
    # Postgres 기본 이름 규칙과 같게 (기존 suppliers_store_id_fkey 와 통일)
    return f'{table}_store_id_fkey'


def check_orphan_rows() -> None:
    """존재하지 않는 매장을 가리키는 행(고아 행)이 있으면 FK 추가 전에 멈춘다.

    자동으로 지우지 않는다. 어떻게 정리할지는 사람이 판단해야 하므로 건수만 알려주고 실패시킨다.
    (Postgres 는 DDL 도 트랜잭션이라, 여기서 멈추면 FK 는 하나도 추가되지 않는다)
    """
    conn = op.get_bind()
    orphans = {}
    for table in TABLES:
        count = conn.execute(sa.text(
            f'select count(*) from {table} x '
            f'where not exists (select 1 from stores s where s.id = x.store_id)'
        )).scalar()
        if count:
            orphans[table] = count

    if orphans:
        detail = ', '.join(f'{t}: {c}건' for t, c in orphans.items())
        raise RuntimeError(
            f'존재하지 않는 store_id 를 가리키는 행이 있어 FK 를 추가할 수 없습니다. ({detail}) '
            '해당 행을 정리한 뒤 다시 실행하세요. 확인 쿼리는 이 마이그레이션 파일 상단에 있습니다.'
        )


def upgrade() -> None:
    check_orphan_rows()
    for table in TABLES:
        op.create_foreign_key(
            fk_name(table), table, 'stores', ['store_id'], ['id'], ondelete='RESTRICT'
        )


def downgrade() -> None:
    # FK 만 제거한다. 데이터·컬럼·인덱스는 그대로 (손실 없음)
    for table in reversed(TABLES):
        op.drop_constraint(fk_name(table), table, type_='foreignkey')
