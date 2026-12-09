"""Cartões de crédito: cadastro, importação da fatura (OFX/CSV) e classificação das compras."""

import base64
import binascii
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session, object_session

from .. import classifier

from ..auth import current_user
from ..card_import import ImportError_, guess_ym, normalize_description, parse_file
from ..db import get_db
from ..models import EXPENSE, BankAccount, CardTransaction, Category, CreditCard, Entry, Invoice, User
from ..months import due_date_for, ensure_month, parse_ym
from ..schemas import (
    CardIn,
    CardOut,
    ImportConfirm,
    ImportFile,
    ImportPreview,
    InvoiceBrief,
    InvoiceOut,
    InvoiceSummary,
    TransactionIn,
    TransactionOut,
    TransactionUpdate,
)

router = APIRouter(prefix="/api", tags=["cartões"], dependencies=[Depends(current_user)])


def _card(db: Session, card_id: int) -> CreditCard:
    card = db.get(CreditCard, card_id)
    if card is None:
        raise HTTPException(status_code=404, detail="Cartão não encontrado.")
    return card


def _check_refs(db: Session, account_id: int | None = None, category_id: int | None = None) -> None:
    if account_id is not None and db.get(BankAccount, account_id) is None:
        raise HTTPException(status_code=422, detail="Conta não existe.")
    if category_id is not None and db.get(Category, category_id) is None:
        raise HTTPException(status_code=422, detail="Categoria não existe.")


# ---------- cadastro ----------
@router.get("/cards", response_model=list[CardOut])
def list_cards(db: Session = Depends(get_db)):
    return db.scalars(select(CreditCard).order_by(CreditCard.active.desc(), CreditCard.name)).all()


@router.post("/cards", response_model=CardOut, status_code=201)
def create_card(body: CardIn, db: Session = Depends(get_db)):
    _check_refs(db, account_id=body.account_id)
    card = CreditCard(**body.model_dump())
    db.add(card)
    db.commit()
    return card


@router.put("/cards/{card_id}", response_model=CardOut)
def update_card(card_id: int, body: CardIn, db: Session = Depends(get_db)):
    _check_refs(db, account_id=body.account_id)
    card = _card(db, card_id)
    for k, v in body.model_dump().items():
        setattr(card, k, v)
    db.commit()
    return card


@router.delete("/cards/{card_id}", status_code=204)
def delete_card(card_id: int, db: Session = Depends(get_db)):
    card = _card(db, card_id)
    if db.scalar(select(Invoice.id).where(Invoice.card_id == card_id).limit(1)) is not None:
        raise HTTPException(status_code=409, detail="O cartão tem faturas importadas. Desative em vez de excluir.")
    db.delete(card)
    db.commit()


# ---------- faturas ----------
def _needs_review(t: CardTransaction) -> bool:
    """Compra que vale a pena olhar: sugestão fraca ou sem categoria, ainda não conferida."""
    if t.reviewed or t.reimbursable:
        return False
    return t.category_id is None or t.confidence is None or t.confidence < classifier.REVIEW_BELOW


def _model_stats(db: Session) -> tuple[int, int]:
    """Acurácia do modelo em todas as faturas: (sugestões conferidas, acertos)."""
    checked = (CardTransaction.reviewed.is_(True)) & (CardTransaction.suggested_category_id.is_not(None))
    total = db.scalar(select(func.count()).where(checked)) or 0
    hits = (
        db.scalar(select(func.count()).where(checked, CardTransaction.category_id == CardTransaction.suggested_category_id))
        or 0
    )
    return total, hits


def _summary(inv: Invoice, with_model: bool = True) -> InvoiceSummary:
    txs = inv.transactions
    by_cat: dict[int | None, int] = defaultdict(int)
    for t in txs:
        if not t.reimbursable:
            by_cat[t.category_id] += t.amount_cents
    reimb = sum(t.amount_cents for t in txs if t.reimbursable)
    total = sum(t.amount_cents for t in txs)
    suggested = [t for t in txs if t.suggested_category_id is not None]
    checked = [t for t in suggested if t.reviewed]
    model = _model_stats(object_session(inv)) if with_model else (0, 0)
    return InvoiceSummary(
        total_cents=total,
        own_cents=total - reimb,
        reimbursable_cents=reimb,
        uncategorized_count=sum(1 for t in txs if t.category_id is None and not t.reimbursable),
        to_review_count=sum(1 for t in txs if _needs_review(t)),
        suggested_count=len(suggested),
        checked_count=len(checked),
        hits_count=sum(1 for t in checked if t.category_id == t.suggested_category_id),
        model_checked_count=model[0],
        model_hits_count=model[1],
        by_category=sorted(
            ({"category_id": k, "cents": v} for k, v in by_cat.items()), key=lambda x: x["cents"], reverse=True
        ),
    )


def _out(inv: Invoice) -> InvoiceOut:
    return InvoiceOut(
        id=inv.id,
        card_id=inv.card_id,
        ym=inv.ym,
        file_name=inv.file_name,
        entry_id=inv.entry_id,
        transactions=[TransactionOut.model_validate(t) for t in inv.transactions],
        summary=_summary(inv),
    )


def _suggest_categories(db: Session, rows: list[TransactionIn], exclude_invoice_id: int | None = None) -> None:
    """Classifica as compras com o modelo treinado no que vocês já classificaram."""
    clf = classifier.build(db, exclude_invoice_id)
    for r in rows:
        s = clf.suggest(r.description)
        r.category_id, r.confidence = s.category_id, s.confidence
        r.reimbursable = r.reimbursable or s.reimbursable


def _sync_entry(db: Session, inv: Invoice, card: CreditCard, user_id: int | None) -> None:
    """Cria/atualiza a despesa "Fatura <cartão>" no mês da fatura com o total."""
    total = sum(t.amount_cents for t in inv.transactions)
    entry = db.get(Entry, inv.entry_id) if inv.entry_id else None
    if entry is None:
        ensure_month(db, inv.ym, user_id)
        entry = Entry(
            ym=inv.ym,
            name=f"Fatura {card.name}",
            kind=EXPENSE,
            due_date=due_date_for(inv.ym, card.due_day),
            expected_cents=max(total, 0),
            account_id=card.account_id,
            created_by_id=user_id,
            updated_by_id=user_id,
        )
        db.add(entry)
        db.flush()
        inv.entry_id = entry.id
    else:
        entry.expected_cents = max(total, 0)
        entry.updated_by_id = user_id


@router.post("/invoices/preview", response_model=ImportPreview)
def preview_invoice(body: ImportFile, db: Session = Depends(get_db)):
    """Lê o arquivo e devolve as compras para conferir antes de importar (nada é gravado)."""
    _card(db, body.card_id)
    try:
        raw = base64.b64decode(body.content_b64, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(status_code=422, detail="Arquivo inválido.")
    try:
        fmt, parsed = parse_file(body.file_name, raw)
    except ImportError_ as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    rows = [
        TransactionIn(date=r.date, description=r.description[:255], amount_cents=r.amount_cents, installment=r.installment)
        for r in parsed
    ]
    ym = guess_ym(body.file_name, parsed)
    existing = db.scalar(select(Invoice.id).where(Invoice.card_id == body.card_id, Invoice.ym == ym))
    _suggest_categories(db, rows, existing)
    exists = existing is not None
    return ImportPreview(
        card_id=body.card_id, format=fmt, ym=ym, exists=exists, rows=rows, total_cents=sum(r.amount_cents for r in rows)
    )


def _key(date_, description: str, amount: int, installment: str) -> tuple:
    return (date_, normalize_description(description), amount, installment)


@router.post("/invoices", response_model=InvoiceOut, status_code=201)
def import_invoice(body: ImportConfirm, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Grava a fatura. Se o cartão já tem fatura no mês, ela é substituída, mantendo a
    classificação (categoria, reembolsável, observação) das compras que continuam nela."""
    parse_ym(body.ym)
    card = _card(db, body.card_id)
    for r in body.rows:
        _check_refs(db, category_id=r.category_id)

    inv = db.scalar(select(Invoice).where(Invoice.card_id == card.id, Invoice.ym == body.ym))
    clf = classifier.build(db, inv.id if inv else None)
    previous: dict[tuple, list[CardTransaction]] = defaultdict(list)
    if inv is None:
        inv = Invoice(card_id=card.id, ym=body.ym, file_name=body.file_name)
        db.add(inv)
    else:
        for t in inv.transactions:
            previous[_key(t.date, t.description, t.amount_cents, t.installment)].append(t)
        inv.transactions.clear()
        inv.file_name = body.file_name

    for r in body.rows:
        old = previous.get(_key(r.date, r.description, r.amount_cents, r.installment))
        kept = old.pop(0) if old else None
        tx = CardTransaction(
            date=r.date, description=r.description, amount_cents=r.amount_cents, installment=r.installment
        )
        if kept and (kept.reviewed or kept.category_id is not None):
            # Reimportação: a compra continua na fatura, mantém o que já estava.
            for f in ("category_id", "reimbursable", "notes", "suggested_category_id", "confidence", "reviewed"):
                setattr(tx, f, getattr(kept, f))
        else:
            s = clf.suggest(r.description)
            tx.suggested_category_id, tx.confidence = s.category_id, s.confidence
            tx.category_id = s.category_id
            if r.category_id is not None and r.category_id != s.category_id:
                tx.category_id, tx.reviewed = r.category_id, True  # escolhida por vocês antes de importar
            tx.reimbursable = (kept.reimbursable if kept else False) or r.reimbursable or s.reimbursable
            tx.notes = kept.notes if kept else ""
        inv.transactions.append(tx)
    db.flush()
    _sync_entry(db, inv, card, user.id)
    db.commit()
    db.refresh(inv)
    return _out(inv)


@router.get("/invoices", response_model=list[InvoiceBrief])
def list_invoices(ym: str, db: Session = Depends(get_db)):
    """Faturas de todos os cartões em um mês (para as abas de cartão)."""
    parse_ym(ym)
    out = []
    for inv in db.scalars(select(Invoice).where(Invoice.ym == ym)):
        s = _summary(inv, with_model=False)
        out.append(
            InvoiceBrief(
                id=inv.id,
                card_id=inv.card_id,
                ym=inv.ym,
                total_cents=s.total_cents,
                uncategorized_count=s.uncategorized_count,
                to_review_count=s.to_review_count,
            )
        )
    return out


@router.get("/invoices/{invoice_id}", response_model=InvoiceOut)
def get_invoice(invoice_id: int, db: Session = Depends(get_db)):
    inv = db.get(Invoice, invoice_id)
    if inv is None:
        raise HTTPException(status_code=404, detail="Fatura não encontrada.")
    return _out(inv)


@router.delete("/invoices/{invoice_id}", status_code=204)
def delete_invoice(invoice_id: int, db: Session = Depends(get_db)):
    """Exclui a fatura. A despesa no mês sai junto, a não ser que já esteja paga."""
    inv = db.get(Invoice, invoice_id)
    if inv is None:
        raise HTTPException(status_code=404, detail="Fatura não encontrada.")
    entry = db.get(Entry, inv.entry_id) if inv.entry_id else None
    if entry is not None and entry.payment_date is None:
        db.delete(entry)
    db.delete(inv)
    db.commit()


@router.patch("/card-transactions/{tx_id}", response_model=InvoiceOut)
def update_transaction(tx_id: int, body: TransactionUpdate, db: Session = Depends(get_db)):
    """Classifica uma compra. Devolve a fatura inteira (totais e outras compras podem mudar)."""
    tx = db.get(CardTransaction, tx_id)
    if tx is None:
        raise HTTPException(status_code=404, detail="Compra não encontrada.")
    data = body.model_dump(exclude_unset=True)
    apply_same = data.pop("apply_to_same", True)
    if "category_id" in data:
        _check_refs(db, category_id=data["category_id"])
        tx.category_id = data["category_id"]
        tx.reviewed = True
        if apply_same and tx.category_id is not None:
            # As outras compras da mesma loja que vocês ainda não conferiram seguem a correção.
            key = normalize_description(tx.description)
            for other in tx.invoice.transactions:
                if other is not tx and not other.reviewed and normalize_description(other.description) == key:
                    other.category_id = tx.category_id
                    other.reviewed = True
    if data.get("reimbursable") is not None:
        tx.reimbursable = data["reimbursable"]
    if data.get("notes") is not None:
        tx.notes = data["notes"]
    if data.get("reviewed") is not None:
        tx.reviewed = data["reviewed"]
    db.commit()
    db.refresh(tx.invoice)
    return _out(tx.invoice)


@router.post("/invoices/{invoice_id}/review-all", response_model=InvoiceOut)
def review_all(invoice_id: int, db: Session = Depends(get_db)):
    """Confirma de uma vez as sugestões da fatura (as compras que têm categoria)."""
    inv = db.get(Invoice, invoice_id)
    if inv is None:
        raise HTTPException(status_code=404, detail="Fatura não encontrada.")
    for t in inv.transactions:
        if t.category_id is not None:
            t.reviewed = True
    db.commit()
    db.refresh(inv)
    return _out(inv)
