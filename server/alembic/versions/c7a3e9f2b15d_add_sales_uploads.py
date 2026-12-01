"""add sales_uploads

판매 CSV 업로드 이력 테이블 추가 (이슈 #54).

- 업로드 1번 = 1행 (파일명, 업로드 시각, 전체/성공/실패 줄 수, 저장 여부)
- store_id FK → stores.id (ON DELETE RESTRICT)

Revision ID: c7a3e9f2b15d
Revises: b6e41d0c9a27
Create Date: 2026-12-01 21:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c7a3e9f2b15d'
down_revision: Union[str, Sequence[str], None] = 'b6e41d0c9a27'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'sales_uploads',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('store_id', sa.Integer(), nullable=False),
        sa.Column('file_name', sa.String(length=255), nullable=False),
        sa.Column('saved', sa.Boolean(), nullable=False),
        sa.Column('total', sa.Integer(), nullable=False),
        sa.Column('success', sa.Integer(), nullable=False),
        sa.Column('failed', sa.Integer(), nullable=False),
        sa.Column('uploaded_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['store_id'], ['stores.id'], name='fk_sales_uploads_store_id_stores', ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_sales_uploads_id'), 'sales_uploads', ['id'], unique=False)
    op.create_index(op.f('ix_sales_uploads_store_id'), 'sales_uploads', ['store_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_sales_uploads_store_id'), table_name='sales_uploads')
    op.drop_index(op.f('ix_sales_uploads_id'), table_name='sales_uploads')
    op.drop_table('sales_uploads')