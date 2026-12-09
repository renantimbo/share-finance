"""Classificação automática das compras do cartão.

Sem IA externa nem biblioteca pesada: um Naive Bayes em Python puro, treinado na hora
com as compras que vocês já classificaram. Cada correção entra no próximo treino.

Ordem de decisão para uma compra:
1. Mesma loja já classificada antes: usa o histórico dela (confiança alta).
2. Senão, o modelo compara as palavras da descrição com tudo que já foi classificado,
   mais uma lista inicial de palavras-chave (iFood → comida, Uber → transporte...),
   para a primeira fatura não chegar vazia.

O treino roda a cada importação (milissegundos para milhares de compras), então não há
arquivo de modelo para guardar nem processo extra na VPS.
"""

import math
import re
from collections import defaultdict
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from .card_import import INSTALLMENT_RE, _plain, normalize_description
from .models import CardTransaction, Category

# Peso de cada exemplo no treino: o que vocês conferiram vale mais que sugestão aceita sem olhar.
W_REVIEWED = 3.0
W_UNREVIEWED = 1.0

MIN_CONFIDENCE = 0.30  # abaixo disso a compra fica sem categoria
REVIEW_BELOW = 0.75  # abaixo disso a compra aparece em "Conferir"
MODEL_CAP = 0.90  # sem histórico da loja, nunca passa disso
STORE_CAP = 0.98
KEYWORD_CONFIDENCE = 0.7  # só pela lista inicial de palavras-chave
ALPHA = 0.1  # suavização de Laplace
TEMPERATURE = 1.3  # Naive Bayes é confiante demais em textos curtos; achata as probabilidades

STOPWORDS = {
    "de", "da", "do", "das", "dos", "e", "com", "br", "sa", "ltda", "me", "eireli", "epp", "pg", "pag",
    "pagseguro", "mp", "mercadopago", "ec", "loja", "www", "http", "https", "the", "of",
    # Marketplaces vendem de tudo: o nome sozinho não diz a categoria.
    "mercadolivre", "mercadolibre", "mlivre", "shopee", "amazon", "amazonmktplc", "aliexpress", "magalu",
}

# (palavras que identificam a categoria pelo nome que vocês deram, palavras-chave das lojas)
SEEDS: list[tuple[tuple[str, ...], str]] = [
    (
        ("comida", "alimenta", "restaurante", "delivery", "lanche", "refeic"),
        "ifood ifd rappi aiqfome restaurante restaurant lanchonete lanches pizzaria pizza burger hamburgueria "
        "mcdonalds mcdonald burguer bk subway outback habibs giraffas spoleto padaria panificadora cafe "
        "cafeteria starbucks acai sorveteria sorvete bar boteco choperia churrascaria sushi temakeria bistro "
        "food foods doceria confeitaria pastelaria",
    ),
    (
        ("mercado", "supermercado", "feira"),
        "supermercado supermercados mercado mercadinho carrefour assai atacadao paodeacucar acucar hortifruti "
        "sacolao atacarejo muffato condor angeloni zaffari savegnago tenda sonda guanabara prezunic hirota "
        "oba hortifrut emporio quitanda",
    ),
    (
        ("transporte", "combustivel", "carro", "mobilidade", "automovel", "veiculo"),
        "uber 99app 99pop 99taxi cabify posto postos shell ipiranga petrobras ale estacionamento estapar "
        "semparar conectcar veloe taggy pedagio combustivel metro cptm bilhete onibus zul",
    ),
    (
        ("saude", "farmacia", "medic"),
        "drogasil raia drogaria drogarias farmacia farmacias panvel paguemenos drogao clinica laboratorio "
        "hospital odonto dentista unimed hapvida amil exame exames fleury dasa sabin onofre nissei",
    ),
    (
        ("casa", "moradia", "lar", "utilidade"),
        "leroy merlin telhanorte tokstok tok stok camicado madeiramadeira mobly casasbahia bahia "
        "magazineluiza pontofrio construcao ferragens ferragem tintas eletrica dicico",
    ),
    (
        ("vestuario", "roupa", "moda", "vestimenta"),
        "renner riachuelo cea zara hering shein centauro netshoes dafiti marisa youcom arezzo havaianas "
        "nike adidas puma calcados sapataria",
    ),
    (
        ("assinatura", "streaming", "servico digital"),
        "netflix spotify prime primevideo disney disneyplus hbo hbomax max globoplay youtube icloud deezer "
        "paramount microsoft chatgpt openai anthropic claude adobe canva dropbox notion",
    ),
    (
        ("lazer", "entretenimento", "diversao"),
        "cinema cinemark kinoplex cinepolis ingresso ingressos sympla eventim ticketmaster steam playstation "
        "xbox nintendo teatro parque show",
    ),
    (
        ("estudo", "educacao", "curso", "escola"),
        "udemy alura coursera hotmart livraria saraiva escola faculdade curso cursos colegio duolingo",
    ),
    (
        ("viagem", "turismo", "ferias"),
        "latam gol azul voegol airbnb booking decolar hotel hoteis pousada maxmilhas cvc smiles hurb "
        "trivago expedia",
    ),
]


def _words(description: str) -> list[str]:
    t = INSTALLMENT_RE.sub("", _plain(description))
    t = re.sub(r"parcela\s*\d+.*$", "", t)
    words = [w for w in re.split(r"[^a-z0-9]+", t) if w]
    return [w for w in words if (not w.isdigit() or w == "99") and len(w) >= 2 and w not in STOPWORDS]


def tokens(description: str) -> list[str]:
    """Palavras da descrição para o modelo: sem acento, sem números de loja, sem parcela.

    Além das palavras soltas, guarda a primeira palavra marcada (^uber) e os pares
    vizinhos (ifood_restaurante), que diferenciam melhor lojas de nome comum.
    """
    words = _words(description)
    out = list(words)
    if words:
        out.append("^" + words[0])
    out += [f"{a}_{b}" for a, b in zip(words, words[1:])]
    return out


@dataclass
class Suggestion:
    category_id: int | None
    confidence: float | None  # 0..1
    reimbursable: bool = False


class Classifier:
    def __init__(self) -> None:
        self.store: dict[str, dict[int, float]] = defaultdict(lambda: defaultdict(float))
        self.store_reimb: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0])  # [peso reembolsável, peso total]
        self.token_w: dict[int, dict[str, float]] = defaultdict(lambda: defaultdict(float))
        self.class_tokens: dict[int, float] = defaultdict(float)
        self.class_docs: dict[int, float] = defaultdict(float)
        self.vocab: set[str] = set()
        self.categories: set[int] = set()
        self.keywords: dict[str, int] = {}  # palavra-chave -> categoria

    # ---------- treino ----------
    def add(self, description: str, category_id: int | None, weight: float, reimbursable: bool = False) -> None:
        key = normalize_description(description)
        if key:
            r = self.store_reimb[key]
            r[0] += weight if reimbursable else 0.0
            r[1] += weight
        if category_id is None or category_id not in self.categories:
            return
        if key:
            self.store[key][category_id] += weight
        self.class_docs[category_id] += weight
        for tok in tokens(description):
            self.token_w[category_id][tok] += weight
            self.class_tokens[category_id] += weight
            self.vocab.add(tok)

    def add_seeds(self, categories: list[Category]) -> None:
        """Liga a lista inicial de palavras-chave às categorias de vocês, pelo nome delas."""
        names = {c.id: _plain(c.name) for c in categories}
        for name_keys, words in SEEDS:
            target = next((cid for cid, n in names.items() if any(k in n for k in name_keys)), None)
            if target is not None:
                for w in words.split():
                    self.keywords.setdefault(w, target)

    # ---------- previsão ----------
    def suggest(self, description: str) -> Suggestion:
        key = normalize_description(description)
        reimb_w, total_w = self.store_reimb.get(key, (0.0, 0.0))
        reimbursable = total_w >= 2 * W_UNREVIEWED and reimb_w / total_w >= 0.75

        # 1. Mesma loja já classificada.
        hist = self.store.get(key)
        if hist:
            cat, w = max(hist.items(), key=lambda kv: kv[1])
            conf = min(w / (sum(hist.values()) + 0.5), STORE_CAP)
            return Suggestion(cat, round(conf, 3), reimbursable)

        # 2. Modelo treinado no histórico + palavras-chave.
        nb_cat, nb_conf = self._naive_bayes(description)
        kw_cat, kw_conf = self._keyword(description)
        if nb_cat is not None and nb_cat == kw_cat:
            cat, conf = nb_cat, min(max(nb_conf, kw_conf) + 0.1, MODEL_CAP)
        elif nb_conf >= kw_conf:
            cat, conf = nb_cat, nb_conf
        else:
            cat, conf = kw_cat, kw_conf
        if cat is None or conf < MIN_CONFIDENCE:
            return Suggestion(None, None, reimbursable)
        return Suggestion(cat, round(conf, 3), reimbursable)

    def _keyword(self, description: str) -> tuple[int | None, float]:
        words = _words(description)
        joined = "".join(words)
        hits: list[int] = []
        for i, w in enumerate(words):
            if w in self.keywords:
                hits.append(self.keywords[w])
        if not hits:  # nomes colados: "paodeacucar", "99app", "mercadolivre"
            hits = [c for kw, c in self.keywords.items() if len(kw) >= 5 and kw in joined]
        if not hits:
            return None, 0.0
        cat = hits[0]  # a primeira palavra costuma ser a loja
        agree = sum(1 for h in hits if h == cat) / len(hits)
        return cat, KEYWORD_CONFIDENCE * agree

    def _naive_bayes(self, description: str) -> tuple[int | None, float]:
        toks = tokens(description)
        known = [t for t in toks if t in self.vocab]
        if not known or not self.class_docs:
            return None, 0.0
        total_docs = sum(self.class_docs.values())
        v = len(self.vocab)
        scores: dict[int, float] = {}
        for c, docs in self.class_docs.items():
            s = math.log(docs / total_docs)
            denom = self.class_tokens[c] + ALPHA * v
            tw = self.token_w[c]
            for t in known:
                s += math.log((tw.get(t, 0.0) + ALPHA) / denom)
            scores[c] = s / TEMPERATURE
        top = max(scores.values())
        exp = {c: math.exp(sc - top) for c, sc in scores.items()}
        best = max(exp, key=exp.get)
        p = exp[best] / sum(exp.values())
        # Poucas palavras reconhecidas na descrição = menos certeza.
        words = _words(description)
        coverage = sum(1 for w in words if w in self.vocab) / max(len(words), 1)
        # Com uma categoria só no histórico, p é sempre 1: não dá para confiar nisso.
        if len(self.class_docs) == 1:
            p = min(p, 0.6)
        return best, min(p * (0.5 + 0.5 * coverage), MODEL_CAP)


def build(db: Session, exclude_invoice_id: int | None = None) -> Classifier:
    """Treina com todas as compras classificadas (as conferidas pesam mais)."""
    clf = Classifier()
    cats = list(db.scalars(select(Category).where(Category.active.is_(True))))
    clf.categories = {c.id for c in cats}
    clf.add_seeds(cats)
    q = select(
        CardTransaction.description, CardTransaction.category_id, CardTransaction.reviewed, CardTransaction.reimbursable
    )
    if exclude_invoice_id is not None:
        # Reimportação: as sugestões ainda não conferidas desta fatura não ensinam nada a si mesmas.
        q = q.where((CardTransaction.invoice_id != exclude_invoice_id) | CardTransaction.reviewed.is_(True))
    for desc, cat, reviewed, reimb in db.execute(q):
        clf.add(desc, cat, W_REVIEWED if reviewed else W_UNREVIEWED, reimb)
    return clf
