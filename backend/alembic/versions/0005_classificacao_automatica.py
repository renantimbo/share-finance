"""compras do cartão: sugestão automática de categoria, confiança e conferência

Revision ID: 0005
Revises: 0004
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '0005'
down_revision: Union[str, Sequence[str], None] = '0004'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('card_transactions') as batch:
        batch.add_column(sa.Column('suggested_category_id', sa.Integer(), nullable=True))
        batch.add_column(sa.Column('confidence', sa.Float(), nullable=True))
        batch.add_column(sa.Column('reviewed', sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.create_foreign_key(
            'fk_card_transactions_suggested_category', 'categories', ['suggested_category_id'], ['id'], ondelete='SET NULL'
        )
    # O que já tinha categoria foi classificado à mão: conta como conferido.
    op.execute('UPDATE card_transactions SET reviewed = 1 WHERE category_id IS NOT NULL')


def downgrade() -> None:
    with op.batch_alter_table('card_transactions') as batch:
        batch.drop_constraint('fk_card_transactions_suggested_category', type_='foreignkey')
        batch.drop_column('reviewed')
        batch.drop_column('confidence')
        batch.drop_column('suggested_category_id')
