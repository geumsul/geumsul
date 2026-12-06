"""one pending draft per store

매장당 대기(PENDING) 발주 초안을 1개로 제한한다 (이슈 #79, PM 결정 A안).
- 새 초안을 만들 때 이전 날짜 PENDING 초안은 EXPIRED(만료)로 바꾼다 (서버 코드)
- 동시에 두 번 생성 요청이 와도 1개만 남도록 부분 유니크 인덱스를 건다 (이 마이그레이션)

order_drafts
- status 값 추가: EXPIRED (varchar 컬럼이라 스키마 변경 없음)
- 부분 유니크 인덱스 uq_order_drafts_store_pending: (store_id) WHERE status = 'PENDING'

기존 데이터 정리
- 매장별 PENDING 초안 중 가장 최근(id 가 가장 큰) 1개만 남기고 나머지는 EXPIRED

downgrade: 인덱스만 지운다 (EXPIRED 로 바꾼 초안은 그대로 남음)

Revision ID: c3e8a1f5d927
Revises: b7d2f4a9c613
Create Date: 2026-12-06 14:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c3e8a1f5d927'
down_revision: Union[str, Sequence[str], None] = 'b7d2f4a9c613'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. 매장별 최신 PENDING 1개만 남기고 만료
    op.execute(
        """
        UPDATE order_drafts
        SET status = 'EXPIRED'
        WHERE status = 'PENDING'
          AND id NOT IN (
              SELECT latest_id FROM (
                  SELECT MAX(id) AS latest_id
                  FROM order_drafts
                  WHERE status = 'PENDING'
                  GROUP BY store_id
              ) AS latest
          )
        """
    )

    # 2. 매장당 PENDING 1개
    op.create_index(
        'uq_order_drafts_store_pending',
        'order_drafts',
        ['store_id'],
        unique=True,
        postgresql_where=sa.text("status = 'PENDING'"),
    )


def downgrade() -> None:
    op.drop_index(
        'uq_order_drafts_store_pending',
        table_name='order_drafts',
        postgresql_where=sa.text("status = 'PENDING'"),
    )