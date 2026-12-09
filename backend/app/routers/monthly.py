"""Controle financeiro mensal: meses e lançamentos."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..auth import current_user
from ..db import get_db
from ..models import BankAccount, Entry, User
from ..months import add_missing_recurring, ensure_month, month_out, parse_ym, should_autogenerate
from ..schemas import EntryCreate, EntryOut, EntryUpdate, MonthOut

router = APIRouter(prefix="/api", tags=["mensal"])


def _check_refs(db: Session, data: dict) -> None:
    if data.get("account_id") is not None and db.get(BankAccount, data["account_id"]) is None:
        raise HTTPException(status_code=422, detail="Conta não existe.")


@router.get("/months/{ym}", response_model=MonthOut)
def get_month(ym: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Abre o mês. Se ainda não existe e não é muito à frente, gera a partir dos recorrentes."""
    parse_ym(ym)
    if should_autogenerate(ym):
        ensure_month(db, ym, user.id)
    return month_out(db, ym)


@router.post("/months/{ym}/sync-recurring", response_model=MonthOut)
def sync_recurring(ym: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Gera o mês (se preciso) e adiciona recorrentes ativos que estiverem faltando."""
    parse_ym(ym)
    _, added = ensure_month(db, ym, user.id)
    if not added:
        add_missing_recurring(db, ym, user.id)
        db.commit()
    return month_out(db, ym)


@router.post("/months/{ym}/entries", response_model=EntryOut, status_code=201)
def create_entry(ym: str, body: EntryCreate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    parse_ym(ym)
    data = body.model_dump()
    _check_refs(db, data)
    ensure_month(db, ym, user.id)
    entry = Entry(ym=ym, **data, created_by_id=user.id, updated_by_id=user.id)
    db.add(entry)
    db.commit()
    return entry


@router.patch("/entries/{entry_id}", response_model=EntryOut)
def update_entry(entry_id: int, body: EntryUpdate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    entry = db.get(Entry, entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Lançamento não encontrado.")
    data = body.model_dump(exclude_unset=True)
    if data.get("name") is None:
        data.pop("name", None)
    if data.get("kind") is None:
        data.pop("kind", None)
    if "expected_cents" in data and data["expected_cents"] is None:
        data["expected_cents"] = 0
    if "notes" in data and data["notes"] is None:
        data["notes"] = ""
    _check_refs(db, data)
    for k, v in data.items():
        setattr(entry, k, v)
    entry.updated_by_id = user.id
    db.commit()
    return entry


@router.delete("/entries/{entry_id}", status_code=204, dependencies=[Depends(current_user)])
def delete_entry(entry_id: int, db: Session = Depends(get_db)):
    entry = db.get(Entry, entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Lançamento não encontrado.")
    db.delete(entry)
    db.commit()
