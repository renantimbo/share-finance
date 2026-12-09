"""Regras do controle mensal: geração a partir dos recorrentes e resumo."""

import calendar
import re
from datetime import date, datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import config
from .models import EXPENSE, INCOME, Entry, Month, RecurringItem
from .schemas import EntryOut, KindSummary, MonthOut, MonthSummary

YM_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
# Meses até "atual + N" são gerados automaticamente ao abrir; mais adiante, só pelo botão.
AUTO_GENERATE_AHEAD = 1


def today() -> date:
    return datetime.now(config.TIMEZONE).date()


def parse_ym(ym: str) -> tuple[int, int]:
    if not YM_RE.match(ym):
        raise HTTPException(status_code=422, detail="Mês deve estar no formato AAAA-MM.")
    y, m = ym.split("-")
    return int(y), int(m)


def shift_ym(ym: str, months: int) -> str:
    y, m = parse_ym(ym)
    idx = y * 12 + (m - 1) + months
    return f"{idx // 12:04d}-{idx % 12 + 1:02d}"


def current_ym() -> str:
    t = today()
    return f"{t.year:04d}-{t.month:02d}"


def due_date_for(ym: str, due_day: int | None) -> date | None:
    if not due_day:
        return None
    y, m = parse_ym(ym)
    return date(y, m, min(due_day, calendar.monthrange(y, m)[1]))


def _naive_utc(dt: datetime) -> datetime:
    # O SQLite devolve datas sem fuso; as recém-criadas na sessão vêm com UTC.
    return dt.replace(tzinfo=None) if dt.tzinfo is None else dt.astimezone(timezone.utc).replace(tzinfo=None)


def expected_for_new_month(item: RecurringItem, prev: Entry | None) -> int:
    """Valor previsto de um recorrente num mês novo: o do mês anterior, a não ser que o
    valor padrão do cadastro tenha sido alterado depois."""
    if prev is None:
        return item.default_amount_cents
    if item.amount_updated_at and _naive_utc(item.amount_updated_at) > _naive_utc(prev.updated_at):
        return item.default_amount_cents
    return prev.expected_cents


def apply_recurring_changes(db: Session, item: RecurringItem, changed: set[str], user_id: int | None) -> int:
    """Leva as mudanças do cadastro para os lançamentos do mês atual em diante que ainda não foram pagos.

    Só os campos alterados são copiados, para não desfazer ajustes feitos à mão em um mês.
    """
    if not changed:
        return 0
    entries = db.scalars(
        select(Entry).where(
            Entry.recurring_item_id == item.id,
            Entry.ym >= current_ym(),
            Entry.payment_date.is_(None),
        )
    ).all()
    for e in entries:
        if "name" in changed:
            e.name = item.name
        if "kind" in changed:
            e.kind = item.kind
        if "due_day" in changed:
            e.due_date = due_date_for(e.ym, item.due_day)
        if "default_amount_cents" in changed:
            e.expected_cents = item.default_amount_cents
        e.updated_by_id = user_id
    return len(entries)


def add_missing_recurring(db: Session, ym: str, user_id: int | None) -> int:
    """Cria no mês os recorrentes ativos que ainda não estão nele.

    Valor previsto e conta vêm do último mês anterior que teve o item
    (assim um reajuste feito em um mês passa para os seguintes); se nunca
    teve, usa o valor padrão do cadastro do recorrente.
    """
    present = set(db.scalars(select(Entry.recurring_item_id).where(Entry.ym == ym, Entry.recurring_item_id.is_not(None))))
    items = db.scalars(select(RecurringItem).where(RecurringItem.active.is_(True))).all()
    added = 0
    for item in items:
        if item.id in present:
            continue
        prev = db.scalar(
            select(Entry)
            .where(Entry.recurring_item_id == item.id, Entry.ym < ym)
            .order_by(Entry.ym.desc())
            .limit(1)
        )
        db.add(
            Entry(
                ym=ym,
                recurring_item_id=item.id,
                name=item.name,
                kind=item.kind,
                due_date=due_date_for(ym, item.due_day),
                expected_cents=expected_for_new_month(item, prev),
                account_id=(prev.account_id if prev and prev.account_id else item.account_id),
                created_by_id=user_id,
                updated_by_id=user_id,
            )
        )
        added += 1
    return added


def add_recurring_to_open_months(db: Session, item: RecurringItem, user_id: int | None) -> int:
    """Põe um recorrente recém-criado (ou reativado) nos meses já abertos, do atual em diante.

    Meses passados não mudam. Meses que ainda não foram abertos o recebem ao serem gerados.
    """
    if not item.active:
        return 0
    months = db.scalars(select(Month.ym).where(Month.ym >= current_ym())).all()
    added = 0
    for ym in months:
        exists = db.scalar(select(Entry.id).where(Entry.ym == ym, Entry.recurring_item_id == item.id).limit(1))
        if exists is not None:
            continue
        db.add(
            Entry(
                ym=ym,
                recurring_item_id=item.id,
                name=item.name,
                kind=item.kind,
                due_date=due_date_for(ym, item.due_day),
                expected_cents=item.default_amount_cents,
                account_id=item.account_id,
                created_by_id=user_id,
                updated_by_id=user_id,
            )
        )
        added += 1
    return added


def ensure_month(db: Session, ym: str, user_id: int | None) -> tuple[Month, int]:
    """Garante que o mês existe; na primeira vez, gera os recorrentes."""
    month = db.get(Month, ym)
    if month is not None:
        return month, 0
    month = Month(ym=ym)
    db.add(month)
    db.flush()
    added = add_missing_recurring(db, ym, user_id)
    db.commit()
    return month, added


def should_autogenerate(ym: str) -> bool:
    return ym <= shift_ym(current_ym(), AUTO_GENERATE_AHEAD)


def _summarize(entries: list[Entry], kind: str, ref: date) -> KindSummary:
    rows = [e for e in entries if e.kind == kind]
    paid = [e for e in rows if e.payment_date is not None]
    unpaid = [e for e in rows if e.payment_date is None]
    overdue = [e for e in unpaid if e.due_date is not None and e.due_date < ref]
    return KindSummary(
        expected_cents=sum(e.expected_cents for e in rows),
        actual_cents=sum(e.actual_cents or 0 for e in rows),
        paid_count=len(paid),
        pending_count=len(unpaid),
        overdue_count=len(overdue),
    )


def month_out(db: Session, ym: str) -> MonthOut:
    entries = list(
        db.scalars(
            select(Entry)
            .where(Entry.ym == ym)
            .order_by(Entry.kind.desc(), Entry.due_date.is_(None), Entry.due_date, Entry.name)
        )
    )
    ref = today()
    income = _summarize(entries, INCOME, ref)
    expense = _summarize(entries, EXPENSE, ref)
    return MonthOut(
        ym=ym,
        generated=db.get(Month, ym) is not None,
        entries=[EntryOut.model_validate(e) for e in entries],
        summary=MonthSummary(
            income=income,
            expense=expense,
            balance_expected_cents=income.expected_cents - expense.expected_cents,
            balance_actual_cents=income.actual_cents - expense.actual_cents,
        ),
    )
