"""Modelos do banco.

Valores monetários são sempre inteiros em centavos (``*_cents``) para não
haver erro de arredondamento. Meses são strings ``YYYY-MM``.
"""

from datetime import date, datetime, timezone

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, select
from sqlalchemy.orm import Mapped, column_property, mapped_column, relationship

from .db import Base

# Tipos de lançamento
EXPENSE = "expense"
INCOME = "income"
KINDS = (EXPENSE, INCOME)

ACCOUNT_KINDS = ("corrente", "poupanca", "investimento", "dinheiro", "outro")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    google_sub: Mapped[str | None] = mapped_column(String(64), unique=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    name: Mapped[str] = mapped_column(String(255), default="")
    picture: Mapped[str] = mapped_column(String(512), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class UserSession(Base):
    __tablename__ = "sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship()


class BankAccount(Base):
    """Conta bancária de onde sai / onde entra o dinheiro."""

    __tablename__ = "bank_accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    bank: Mapped[str] = mapped_column(String(100), default="")
    kind: Mapped[str] = mapped_column(String(20), default="corrente")
    # Cor da conta: aparece na tabela do mês para diferenciar as contas de relance.
    color: Mapped[str] = mapped_column(String(9), default="#475569", server_default="#475569")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Category(Base):
    """Categoria dos gastos (Comida, Lazer, Estudo...): compras do cartão e despesas do controle mensal."""

    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    color: Mapped[str] = mapped_column(String(9), default="#1D9E75")
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class RecurringItem(Base):
    """Modelo de item que se repete todo mês (aluguel, luz, salário...)."""

    __tablename__ = "recurring_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150))
    kind: Mapped[str] = mapped_column(String(10), default=EXPENSE)
    default_amount_cents: Mapped[int] = mapped_column(Integer, default=0)
    due_day: Mapped[int | None] = mapped_column(Integer)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("bank_accounts.id", ondelete="SET NULL"))
    # Vale para o item em todos os meses (ver months.set_recurring_category).
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id", ondelete="SET NULL"), index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # Quando o valor padrão foi alterado no cadastro. Na geração de um mês novo, vale a mudança
    # mais recente: a do cadastro ou a feita no lançamento do mês anterior.
    amount_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Month(Base):
    """Marca que um mês já foi gerado, para não recriar itens apagados."""

    __tablename__ = "months"

    ym: Mapped[str] = mapped_column(String(7), primary_key=True)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Entry(Base):
    """Lançamento de um mês: despesa ou receita, prevista e realizada."""

    __tablename__ = "entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    ym: Mapped[str] = mapped_column(ForeignKey("months.ym", ondelete="CASCADE"), index=True)
    recurring_item_id: Mapped[int | None] = mapped_column(
        ForeignKey("recurring_items.id", ondelete="SET NULL"), index=True
    )
    name: Mapped[str] = mapped_column(String(150))
    kind: Mapped[str] = mapped_column(String(10), default=EXPENSE)
    due_date: Mapped[date | None] = mapped_column(Date)
    payment_date: Mapped[date | None] = mapped_column(Date)
    expected_cents: Mapped[int] = mapped_column(Integer, default=0)
    actual_cents: Mapped[int | None] = mapped_column(Integer)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("bank_accounts.id", ondelete="SET NULL"))
    # Só em despesas. A despesa de uma fatura não tem: as categorias são as das compras dela.
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id", ondelete="SET NULL"), index=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class CreditCard(Base):
    """Cartão de crédito (Nubank, C6...). Cada fatura importada vira uma despesa no mês."""

    __tablename__ = "credit_cards"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    bank: Mapped[str] = mapped_column(String(100), default="")
    color: Mapped[str] = mapped_column(String(9), default="#7C3AED")
    # Dia de vencimento da fatura: data da despesa "Fatura <cartão>" no controle mensal.
    due_day: Mapped[int | None] = mapped_column(Integer)
    # Conta que costuma pagar a fatura (vai para a despesa no mês).
    account_id: Mapped[int | None] = mapped_column(ForeignKey("bank_accounts.id", ondelete="SET NULL"))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Invoice(Base):
    """Fatura de um cartão em um mês (o mês do vencimento). Uma por cartão e mês."""

    __tablename__ = "invoices"
    __table_args__ = (UniqueConstraint("card_id", "ym", name="uq_invoice_card_ym"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    card_id: Mapped[int] = mapped_column(ForeignKey("credit_cards.id", ondelete="CASCADE"), index=True)
    ym: Mapped[str] = mapped_column(String(7), index=True)
    file_name: Mapped[str] = mapped_column(String(255), default="")
    # Despesa "Fatura <cartão>" criada no controle mensal.
    entry_id: Mapped[int | None] = mapped_column(ForeignKey("entries.id", ondelete="SET NULL"))
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    transactions: Mapped[list["CardTransaction"]] = relationship(
        back_populates="invoice", cascade="all, delete-orphan", order_by="CardTransaction.date, CardTransaction.id"
    )


class CardTransaction(Base):
    """Compra (ou estorno, com valor negativo) de uma fatura."""

    __tablename__ = "card_transactions"

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"), index=True)
    date: Mapped[date] = mapped_column(Date)
    description: Mapped[str] = mapped_column(String(255))
    # Positivo = gasto; negativo = estorno/crédito.
    amount_cents: Mapped[int] = mapped_column(Integer)
    installment: Mapped[str] = mapped_column(String(10), default="")  # "2/6"
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id", ondelete="SET NULL"), index=True)
    # Gasto que a empresa reembolsa (não é gasto "nosso").
    reimbursable: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str] = mapped_column(Text, default="")
    # Classificação automática: o que o modelo sugeriu na importação e com que confiança (0..1).
    suggested_category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id", ondelete="SET NULL"))
    confidence: Mapped[float | None] = mapped_column(Float)
    # Conferida por vocês (mudou a categoria ou confirmou a sugestão). Mede a acurácia e pesa mais no treino.
    reviewed: Mapped[bool] = mapped_column(Boolean, default=False)

    invoice: Mapped[Invoice] = relationship(back_populates="transactions")


# Fatura que gerou a despesa (None nas outras). Só leitura.
Entry.invoice_id = column_property(
    select(Invoice.id).where(Invoice.entry_id == Entry.id).limit(1).correlate_except(Invoice).scalar_subquery()
)
