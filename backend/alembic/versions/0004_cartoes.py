"""cartões de crédito, faturas e compras da fatura

Revision ID: 0004
Revises: 0003
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '0004'
down_revision: Union[str, Sequence[str], None] = '0003'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'credit_cards',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('bank', sa.String(100), nullable=False),
        sa.Column('color', sa.String(9), nullable=False),
        sa.Column('due_day', sa.Integer(), nullable=True),
        sa.Column('account_id', sa.Integer(), sa.ForeignKey('bank_accounts.id', ondelete='SET NULL'), nullable=True),
        sa.Column('active', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        'invoices',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('card_id', sa.Integer(), sa.ForeignKey('credit_cards.id', ondelete='CASCADE'), nullable=False),
        sa.Column('ym', sa.String(7), nullable=False),
        sa.Column('file_name', sa.String(255), nullable=False),
        sa.Column('entry_id', sa.Integer(), sa.ForeignKey('entries.id', ondelete='SET NULL'), nullable=True),
        sa.Column('imported_at', sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint('card_id', 'ym', name='uq_invoice_card_ym'),
    )
    op.create_index('ix_invoices_card_id', 'invoices', ['card_id'])
    op.create_index('ix_invoices_ym', 'invoices', ['ym'])
    op.create_table(
        'card_transactions',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('invoice_id', sa.Integer(), sa.ForeignKey('invoices.id', ondelete='CASCADE'), nullable=False),
        sa.Column('date', sa.Date(), nullable=False),
        sa.Column('description', sa.String(255), nullable=False),
        sa.Column('amount_cents', sa.Integer(), nullable=False),
        sa.Column('installment', sa.String(10), nullable=False),
        sa.Column('category_id', sa.Integer(), sa.ForeignKey('categories.id', ondelete='SET NULL'), nullable=True),
        sa.Column('reimbursable', sa.Boolean(), nullable=False),
        sa.Column('notes', sa.Text(), nullable=False),
    )
    op.create_index('ix_card_transactions_invoice_id', 'card_transactions', ['invoice_id'])
    op.create_index('ix_card_transactions_category_id', 'card_transactions', ['category_id'])


def downgrade() -> None:
    op.drop_table('card_transactions')
    op.drop_table('invoices')
    op.drop_table('credit_cards')
