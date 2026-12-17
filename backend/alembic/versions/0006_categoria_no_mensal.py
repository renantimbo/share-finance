"""categoria nos lançamentos do mês e nos recorrentes

Revision ID: 0006
Revises: 0005
"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = '0006'
down_revision: Union[str, Sequence[str], None] = '0005'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = ('entries', 'recurring_items')


def upgrade() -> None:
    # ADD COLUMN direto, sem batch_alter_table: o batch recria a tabela, e o DROP da antiga com
    # foreign_keys=ON apagaria os vínculos que apontam para ela (fatura -> despesa, lançamento -> recorrente).
    for table in TABLES:
        op.execute(
            f'ALTER TABLE {table} ADD COLUMN category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL'
        )
        op.create_index(f'ix_{table}_category_id', table, ['category_id'])


def downgrade() -> None:
    for table in TABLES:
        op.drop_index(f'ix_{table}_category_id', table_name=table)
        op.execute(f'ALTER TABLE {table} DROP COLUMN category_id')
