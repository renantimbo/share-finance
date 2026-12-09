"""Leitura de faturas de cartão em OFX ou CSV (Nubank, C6 e formatos parecidos).

Tudo vira uma lista de compras com valor em centavos: positivo = gasto, negativo = estorno/crédito.
Os pagamentos da fatura anterior ("Pagamento recebido") são descartados, porque não são gastos.
"""

import csv
import io
import re
import unicodedata
from dataclasses import dataclass
from datetime import date

PAYMENT_RE = re.compile(r"pagamento|pagto|payment|inclusao de pagamento", re.I)
INSTALLMENT_RE = re.compile(r"(?:parcela\s*)?(\d{1,2})\s*/\s*(\d{1,2})\s*$", re.I)
FILE_DATE_RE = re.compile(r"(20\d{2})[-_.]?(0[1-9]|1[0-2])(?:[-_.]?(0[1-9]|[12]\d|3[01]))?")


class ImportError_(ValueError):
    """Arquivo que não deu para ler. A mensagem vai para o usuário."""


@dataclass
class Row:
    date: date
    description: str
    amount_cents: int
    installment: str = ""


def decode(raw: bytes) -> str:
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1")


def _plain(text: str) -> str:
    """Minúsculas e sem acento, para comparar cabeçalhos e descrições."""
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c)).lower().strip()


def normalize_description(text: str) -> str:
    """Chave para reconhecer a mesma loja em faturas diferentes (sem parcela, números e pontuação)."""
    t = _plain(text)
    t = INSTALLMENT_RE.sub("", t)
    t = re.sub(r"parcela\s*\d+.*$", "", t)
    t = re.sub(r"[^a-z ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def parse_money(text: str) -> int:
    t = text.strip().replace("R$", "").replace(" ", "").replace(" ", "")
    neg = t.startswith("-") or (t.startswith("(") and t.endswith(")"))
    t = t.strip("-()+")
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    if not t:
        raise ValueError("vazio")
    cents = round(float(t) * 100)
    return -cents if neg else cents


def parse_date(text: str) -> date:
    t = text.strip()
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", t)
    if m:
        return date(int(m[1]), int(m[2]), int(m[3]))
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{2,4})", t)
    if m:
        y = int(m[3])
        return date(y + 2000 if y < 100 else y, int(m[2]), int(m[1]))
    m = re.match(r"^(\d{4})(\d{2})(\d{2})", t)  # OFX: 20261210 ou 20261210120000[-3:BRT]
    if m:
        return date(int(m[1]), int(m[2]), int(m[3]))
    raise ValueError(f"data inválida: {text!r}")


def split_installment(description: str, explicit: str = "") -> tuple[str, str]:
    """Separa "Loja X - Parcela 2/6" em ("Loja X", "2/6")."""
    exp = explicit.strip()
    m = INSTALLMENT_RE.search(exp) if exp else None
    if m:
        return description.strip(), f"{int(m[1])}/{int(m[2])}"
    m = INSTALLMENT_RE.search(description)
    if m and int(m[2]) > 1:
        clean = description[: m.start()].rstrip(" -–:").strip()
        clean = re.sub(r"\s*-?\s*parcela\s*$", "", clean, flags=re.I)
        return clean or description.strip(), f"{int(m[1])}/{int(m[2])}"
    return description.strip(), ""


# ---------- OFX ----------
def _ofx_tag(block: str, tag: str) -> str:
    m = re.search(rf"<{tag}>([^<\r\n]*)", block, re.I)
    return m[1].strip() if m else ""


def parse_ofx(text: str) -> list[Row]:
    rows: list[Row] = []
    for block in re.findall(r"<STMTTRN>(.*?)(?:</STMTTRN>|(?=<STMTTRN>)|(?=</BANKTRANLIST>))", text, re.S | re.I):
        amount = _ofx_tag(block, "TRNAMT")
        posted = _ofx_tag(block, "DTPOSTED")
        desc = _ofx_tag(block, "MEMO") or _ofx_tag(block, "NAME")
        if not amount or not posted:
            continue
        # No OFX de cartão o gasto vem negativo; aqui gasto é positivo.
        cents = -parse_money(amount)
        desc, inst = split_installment(desc)
        rows.append(Row(parse_date(posted), desc, cents, inst))
    return rows


# ---------- CSV ----------
DATE_COLS = ("data de compra", "data da compra", "data compra", "date", "data", "data lancamento", "data do lancamento")
DESC_COLS = ("descricao", "title", "description", "estabelecimento", "lancamento", "historico", "nome")
AMOUNT_COLS = ("valor (em r$)", "valor em r$", "valor (r$)", "amount", "valor", "valor brl")
INST_COLS = ("parcela", "parcelas", "installment", "installments")


def _find(header: list[str], options: tuple[str, ...]) -> int | None:
    for opt in options:
        for i, h in enumerate(header):
            if h == opt:
                return i
    for opt in options:
        for i, h in enumerate(header):
            if h.startswith(opt):
                return i
    return None


def parse_csv(text: str) -> list[Row]:
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        raise ImportError_("O arquivo está vazio.")
    delim = ";" if lines[0].count(";") > lines[0].count(",") else ","
    reader = list(csv.reader(io.StringIO("\n".join(lines)), delimiter=delim))
    header = [_plain(h) for h in reader[0]]
    i_date, i_desc, i_amount = _find(header, DATE_COLS), _find(header, DESC_COLS), _find(header, AMOUNT_COLS)
    i_inst = _find(header, INST_COLS)
    if i_date is None or i_desc is None or i_amount is None:
        raise ImportError_(
            "Não reconheci as colunas do CSV (preciso de data, descrição e valor). "
            f"Cabeçalho encontrado: {', '.join(reader[0])}"
        )
    rows: list[Row] = []
    for n, rec in enumerate(reader[1:], start=2):
        if len(rec) <= max(i_date, i_desc, i_amount):
            continue
        try:
            d = parse_date(rec[i_date])
            cents = parse_money(rec[i_amount])
        except ValueError as exc:
            raise ImportError_(f"Linha {n} do CSV: {exc}") from exc
        inst_raw = rec[i_inst] if i_inst is not None and i_inst < len(rec) else ""
        desc, inst = split_installment(rec[i_desc], inst_raw)
        rows.append(Row(d, desc, cents, inst))
    # Alguns bancos exportam o gasto negativo: se quase tudo é negativo, inverte.
    if rows and sum(r.amount_cents < 0 for r in rows) > len(rows) / 2:
        for r in rows:
            r.amount_cents = -r.amount_cents
    return rows


def parse_file(file_name: str, raw: bytes) -> tuple[str, list[Row]]:
    """Devolve (formato, compras), já sem os pagamentos da fatura anterior."""
    text = decode(raw)
    is_ofx = file_name.lower().endswith(".ofx") or "<OFX>" in text.upper() or "OFXHEADER" in text.upper()
    try:
        rows = parse_ofx(text) if is_ofx else parse_csv(text)
    except ImportError_:
        raise
    except Exception as exc:  # arquivo fora do padrão esperado
        raise ImportError_(f"Não consegui ler o arquivo: {exc}") from exc
    rows = [r for r in rows if not (r.amount_cents < 0 and PAYMENT_RE.search(_plain(r.description)))]
    if not rows:
        raise ImportError_("Não encontrei compras no arquivo.")
    return ("ofx" if is_ofx else "csv"), rows


def guess_ym(file_name: str, rows: list[Row]) -> str:
    """Mês da fatura (o do vencimento): pela data no nome do arquivo, se houver; senão, o mês seguinte à última compra."""
    m = FILE_DATE_RE.search(file_name)
    if m:
        return f"{m[1]}-{m[2]}"
    last = max(r.date for r in rows)
    idx = last.year * 12 + last.month  # mês seguinte (month é 1-12)
    return f"{idx // 12:04d}-{idx % 12 + 1:02d}"
