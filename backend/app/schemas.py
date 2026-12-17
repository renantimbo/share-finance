"""Modelos de entrada/saída da API (pydantic)."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Kind = Literal["expense", "income"]
AccountKind = Literal["corrente", "poupanca", "investimento", "dinheiro", "outro"]
HexColor = Field(default="#1D9E75", pattern=r"^#[0-9a-fA-F]{6}$")


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- usuário ----------
class UserOut(ORM):
    id: int
    email: str
    name: str
    picture: str


# ---------- contas bancárias ----------
class AccountIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    bank: str = Field(default="", max_length=100)
    kind: AccountKind = "corrente"
    color: str = Field(default="#475569", pattern=r"^#[0-9a-fA-F]{6}$")
    active: bool = True


class AccountOut(ORM):
    id: int
    name: str
    bank: str
    kind: str
    color: str
    active: bool


# ---------- categorias ----------
class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    color: str = HexColor
    active: bool = True


class CategoryOut(ORM):
    id: int
    name: str
    color: str
    active: bool


# ---------- recorrentes ----------
class RecurringIn(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    kind: Kind = "expense"
    default_amount_cents: int = Field(default=0, ge=0)
    due_day: int | None = Field(default=None, ge=1, le=31)
    account_id: int | None = None
    category_id: int | None = None
    active: bool = True
    notes: str = ""


class RecurringOut(ORM):
    id: int
    name: str
    kind: str
    default_amount_cents: int
    due_day: int | None
    account_id: int | None
    category_id: int | None
    active: bool
    notes: str


# ---------- lançamentos ----------
class EntryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    kind: Kind = "expense"
    due_date: date | None = None
    payment_date: date | None = None
    expected_cents: int = Field(default=0, ge=0)
    actual_cents: int | None = Field(default=None, ge=0)
    account_id: int | None = None
    category_id: int | None = None
    notes: str = ""


class EntryUpdate(BaseModel):
    """Todos os campos opcionais: só o que vier é alterado."""

    name: str | None = Field(default=None, min_length=1, max_length=150)
    kind: Kind | None = None
    due_date: date | None = None
    payment_date: date | None = None
    expected_cents: int | None = Field(default=None, ge=0)
    actual_cents: int | None = Field(default=None, ge=0)
    account_id: int | None = None
    category_id: int | None = None
    notes: str | None = None


class EntryOut(ORM):
    id: int
    ym: str
    recurring_item_id: int | None
    name: str
    kind: str
    due_date: date | None
    payment_date: date | None
    expected_cents: int
    actual_cents: int | None
    account_id: int | None
    category_id: int | None
    invoice_id: int | None  # preenchido na despesa "Fatura <cartão>"
    notes: str


class KindSummary(BaseModel):
    expected_cents: int
    actual_cents: int
    paid_count: int
    pending_count: int
    overdue_count: int


class MonthSummary(BaseModel):
    income: KindSummary
    expense: KindSummary
    balance_expected_cents: int
    balance_actual_cents: int


class CategoryTotal(BaseModel):
    category_id: int | None
    cents: int
    monthly_cents: int  # despesas do controle mensal
    card_cents: int  # compras do cartão, sem as reembolsáveis


class MonthOut(BaseModel):
    ym: str
    generated: bool
    entries: list[EntryOut]
    summary: MonthSummary
    by_category: list[CategoryTotal]


# ---------- cartões ----------
class CardIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    bank: str = Field(default="", max_length=100)
    color: str = Field(default="#7C3AED", pattern=r"^#[0-9a-fA-F]{6}$")
    due_day: int | None = Field(default=None, ge=1, le=31)
    account_id: int | None = None
    active: bool = True


class CardOut(ORM):
    id: int
    name: str
    bank: str
    color: str
    due_day: int | None
    account_id: int | None
    active: bool


class ImportFile(BaseModel):
    card_id: int
    file_name: str = Field(max_length=255)
    content_b64: str = Field(max_length=10_000_000)


class TransactionIn(BaseModel):
    date: date
    description: str = Field(min_length=1, max_length=255)
    amount_cents: int
    installment: str = Field(default="", max_length=10)
    category_id: int | None = None
    reimbursable: bool = False
    # Confiança da categoria sugerida pelo modelo (0..1); None = sem sugestão.
    confidence: float | None = Field(default=None, ge=0, le=1)


class ImportPreview(BaseModel):
    card_id: int
    format: str
    ym: str
    exists: bool
    rows: list[TransactionIn]
    total_cents: int


class ImportConfirm(BaseModel):
    card_id: int
    ym: str
    file_name: str = Field(default="", max_length=255)
    rows: list[TransactionIn] = Field(min_length=1)


class TransactionOut(ORM):
    id: int
    date: date
    description: str
    amount_cents: int
    installment: str
    category_id: int | None
    reimbursable: bool
    notes: str
    suggested_category_id: int | None
    confidence: float | None
    reviewed: bool


class TransactionUpdate(BaseModel):
    category_id: int | None = None
    reimbursable: bool | None = None
    notes: str | None = None
    reviewed: bool | None = None  # confirmar a sugestão sem mudar a categoria
    # Ao escolher a categoria, aplica também às compras sem categoria da mesma loja nesta fatura.
    apply_to_same: bool = True


class InvoiceSummary(BaseModel):
    total_cents: int
    own_cents: int
    reimbursable_cents: int
    uncategorized_count: int
    by_category: list[dict]
    # Classificação automática
    to_review_count: int  # sugestões de baixa confiança (ou sem categoria) ainda não conferidas
    suggested_count: int  # compras que receberam sugestão
    checked_count: int  # dessas, quantas vocês já conferiram
    hits_count: int  # conferidas em que a sugestão estava certa
    model_checked_count: int  # o mesmo, somando todas as faturas
    model_hits_count: int


class InvoiceOut(BaseModel):
    id: int
    card_id: int
    ym: str
    file_name: str
    entry_id: int | None
    transactions: list[TransactionOut]
    summary: InvoiceSummary


class InvoiceBrief(BaseModel):
    id: int
    card_id: int
    ym: str
    total_cents: int
    uncategorized_count: int
    to_review_count: int
