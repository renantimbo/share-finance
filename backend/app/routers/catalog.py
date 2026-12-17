"""Cadastros: contas bancárias, categorias e itens recorrentes."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import current_user
from ..db import get_db
from ..models import INCOME, BankAccount, CardTransaction, Category, CreditCard, Entry, RecurringItem, User, utcnow
from ..months import add_recurring_to_open_months, apply_recurring_changes, set_recurring_category
from ..schemas import AccountIn, AccountOut, CategoryIn, CategoryOut, RecurringIn, RecurringOut

# Campos do recorrente que, ao mudar no cadastro, são levados aos lançamentos ainda não pagos.
PROPAGATED = ("name", "kind", "due_day", "default_amount_cents")

router = APIRouter(prefix="/api", tags=["cadastros"], dependencies=[Depends(current_user)])


def _get(db: Session, model, obj_id: int):
    obj = db.get(model, obj_id)
    if obj is None:
        raise HTTPException(status_code=404, detail="Registro não encontrado.")
    return obj


def _apply(obj, data: dict):
    for k, v in data.items():
        setattr(obj, k, v)
    return obj


def _check_account(db: Session, account_id: int | None) -> None:
    if account_id is not None and db.get(BankAccount, account_id) is None:
        raise HTTPException(status_code=422, detail="Conta não existe.")


def _recurring_data(db: Session, body: RecurringIn) -> dict:
    _check_account(db, body.account_id)
    if body.category_id is not None and db.get(Category, body.category_id) is None:
        raise HTTPException(status_code=422, detail="Categoria não existe.")
    data = body.model_dump()
    if data["kind"] == INCOME:
        data["category_id"] = None  # categoria é só de gastos
    return data


def _in_use(db: Session, *conditions) -> bool:
    return any(db.scalar(select(func.count()).where(c)) for c in conditions)


IN_USE_MSG = "Está em uso em lançamentos, recorrentes ou cartões. Desative em vez de excluir, para manter o histórico."


# ---------- contas bancárias ----------
@router.get("/accounts", response_model=list[AccountOut])
def list_accounts(db: Session = Depends(get_db)):
    return db.scalars(select(BankAccount).order_by(BankAccount.active.desc(), BankAccount.name)).all()


@router.post("/accounts", response_model=AccountOut, status_code=201)
def create_account(body: AccountIn, db: Session = Depends(get_db)):
    obj = BankAccount(**body.model_dump())
    db.add(obj)
    db.commit()
    return obj


@router.put("/accounts/{obj_id}", response_model=AccountOut)
def update_account(obj_id: int, body: AccountIn, db: Session = Depends(get_db)):
    obj = _apply(_get(db, BankAccount, obj_id), body.model_dump())
    db.commit()
    return obj


@router.delete("/accounts/{obj_id}", status_code=204)
def delete_account(obj_id: int, db: Session = Depends(get_db)):
    obj = _get(db, BankAccount, obj_id)
    if _in_use(db, Entry.account_id == obj_id, RecurringItem.account_id == obj_id, CreditCard.account_id == obj_id):
        raise HTTPException(status_code=409, detail=IN_USE_MSG)
    db.delete(obj)
    db.commit()


# ---------- categorias ----------
@router.get("/categories", response_model=list[CategoryOut])
def list_categories(db: Session = Depends(get_db)):
    return db.scalars(select(Category).order_by(Category.active.desc(), Category.name)).all()


@router.post("/categories", response_model=CategoryOut, status_code=201)
def create_category(body: CategoryIn, db: Session = Depends(get_db)):
    obj = Category(**body.model_dump())
    db.add(obj)
    db.commit()
    return obj


@router.put("/categories/{obj_id}", response_model=CategoryOut)
def update_category(obj_id: int, body: CategoryIn, db: Session = Depends(get_db)):
    obj = _apply(_get(db, Category, obj_id), body.model_dump())
    db.commit()
    return obj


@router.delete("/categories/{obj_id}", status_code=204)
def delete_category(obj_id: int, db: Session = Depends(get_db)):
    obj = _get(db, Category, obj_id)
    if _in_use(
        db, CardTransaction.category_id == obj_id, Entry.category_id == obj_id, RecurringItem.category_id == obj_id
    ):
        raise HTTPException(status_code=409, detail=IN_USE_MSG)
    db.delete(obj)
    db.commit()


# ---------- recorrentes ----------
@router.get("/recurring", response_model=list[RecurringOut])
def list_recurring(db: Session = Depends(get_db)):
    return db.scalars(
        select(RecurringItem).order_by(RecurringItem.active.desc(), RecurringItem.kind, RecurringItem.name)
    ).all()


@router.post("/recurring", response_model=RecurringOut, status_code=201)
def create_recurring(body: RecurringIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    obj = RecurringItem(**_recurring_data(db, body))
    db.add(obj)
    db.flush()
    # Entra já no mês atual (e nos seguintes já abertos), sem precisar de "Recorrentes faltando".
    add_recurring_to_open_months(db, obj, user.id)
    db.commit()
    return obj


@router.put("/recurring/{obj_id}", response_model=RecurringOut)
def update_recurring(
    obj_id: int, body: RecurringIn, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    obj = _get(db, RecurringItem, obj_id)
    data = _recurring_data(db, body)
    reactivated = not obj.active and body.active
    changed = {k for k in PROPAGATED if getattr(obj, k) != data[k]}
    if obj.category_id != data["category_id"]:
        set_recurring_category(db, obj, data["category_id"])
    _apply(obj, data)
    if "default_amount_cents" in changed:
        obj.amount_updated_at = utcnow()
    # Mês atual em diante, só o que ainda não foi pago; meses passados ficam como estão.
    apply_recurring_changes(db, obj, changed, user.id)
    if reactivated:
        add_recurring_to_open_months(db, obj, user.id)
    db.commit()
    return obj


@router.delete("/recurring/{obj_id}", status_code=204)
def delete_recurring(obj_id: int, db: Session = Depends(get_db)):
    # Lançamentos já gerados continuam existindo (recurring_item_id vira NULL).
    db.delete(_get(db, RecurringItem, obj_id))
    db.commit()
