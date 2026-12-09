"""conta bancária: cor para identificar a conta na tabela

Revision ID: 0003
Revises: 0002
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '0003'
down_revision: Union[str, Sequence[str], None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Mesma paleta do front (ACCOUNT_COLORS); as contas existentes recebem uma cor cada.
PALETTE = ['#1D4ED8', '#7C3AED', '#DB2777', '#EA580C', '#059669', '#0891B2', '#CA8A04', '#DC2626', '#475569', '#65A30D']


def upgrade() -> None:
    with op.batch_alter_table('bank_accounts') as batch:
        batch.add_column(sa.Column('color', sa.String(9), nullable=False, server_default='#475569'))
    conn = op.get_bind()
    ids = [r[0] for r in conn.execute(sa.text('SELECT id FROM bank_accounts ORDER BY id'))]
    for i, acc_id in enumerate(ids):
        conn.execute(
            sa.text('UPDATE bank_accounts SET color = :c WHERE id = :id'),
            {'c': PALETTE[i % len(PALETTE)], 'id': acc_id},
        )


def downgrade() -> None:
    with op.batch_alter_table('bank_accounts') as batch:
        batch.drop_column('color')
