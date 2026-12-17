import base64

NUBANK_CSV = """date,title,amount
2026-11-03,Uber *Trip,23.45
2026-11-05,Ifood *Restaurante,58.90
2026-11-07,Loja Magazine - Parcela 2/6,150.00
2026-11-10,Pagamento recebido,-1200.00
2026-11-12,Estorno Uber,-23.45
"""

C6_CSV = """Data de Compra;Nome no Cartão;Final do Cartão;Categoria;Descrição;Parcela;Valor (em US$);Cotação (em R$);Valor (em R$)
03/11/2026;RENAN;1234;Transporte;UBER   *TRIP;Única;0;0;23,45
05/11/2026;RENAN;1234;Restaurante;IFOOD *RESTAURANTE;Única;0;0;1.058,90
07/11/2026;RENAN;1234;Varejo;MAGAZINE;2/6;0;0;150,00
15/11/2026;RENAN;1234;;Inclusao de Pagamento;Única;0;0;-900,00
"""

OFX = """OFXHEADER:100
DATA:OFXSGML
<OFX><CREDITCARDMSGSRSV1><CCSTMTTRNRS><CCSTMTRS><BANKTRANLIST>
<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20261103000000[-3:BRT]<TRNAMT>-23.45<FITID>a1<MEMO>Uber *Trip</STMTTRN>
<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20261107000000[-3:BRT]<TRNAMT>-150.00<FITID>a2<MEMO>Loja Magazine - Parcela 2/6</STMTTRN>
<STMTTRN><TRNTYPE>CREDIT<DTPOSTED>20261110000000[-3:BRT]<TRNAMT>1200.00<FITID>a3<MEMO>Pagamento recebido</STMTTRN>
</BANKTRANLIST></CCSTMTRS></CCSTMTTRNRS></CREDITCARDMSGSRSV1></OFX>
"""


def _b64(text, enc="utf-8"):
    return base64.b64encode(text.encode(enc)).decode()


def _card(client, **kw):
    acc = client.post("/api/accounts", json={"name": "Nu Renan"}).json()
    return client.post("/api/cards", json={"name": "Nubank", "due_day": 10, "account_id": acc["id"], **kw}).json()


def _preview(client, card, text, name="Nubank_2026-12-10.csv", enc="utf-8"):
    r = client.post("/api/invoices/preview", json={"card_id": card["id"], "file_name": name, "content_b64": _b64(text, enc)})
    assert r.status_code == 200, r.text
    return r.json()


def _import(client, card, pv, ym=None):
    r = client.post("/api/invoices", json={"card_id": card["id"], "ym": ym or pv["ym"], "file_name": "f", "rows": pv["rows"]})
    assert r.status_code == 201, r.text
    return r.json()


def test_nubank_csv_preview(client):
    card = _card(client)
    pv = _preview(client, card, NUBANK_CSV)
    assert pv["ym"] == "2026-12" and pv["format"] == "csv"
    descs = [r["description"] for r in pv["rows"]]
    assert "Pagamento recebido" not in descs  # pagamento da fatura anterior sai
    mag = next(r for r in pv["rows"] if r["description"] == "Loja Magazine")
    assert mag["installment"] == "2/6" and mag["amount_cents"] == 15000
    assert pv["total_cents"] == 2345 + 5890 + 15000 - 2345  # estorno entra negativo


def test_c6_csv_cp1252_and_ofx(client):
    card = _card(client)
    pv = _preview(client, card, C6_CSV, name="fatura.csv", enc="cp1252")
    assert pv["ym"] == "2026-12"  # mês seguinte à última compra
    assert [r["amount_cents"] for r in pv["rows"]] == [2345, 105890, 15000]
    assert pv["rows"][2]["installment"] == "2/6"
    pv = _preview(client, card, OFX, name="extrato.ofx")
    assert pv["format"] == "ofx"
    assert [(r["description"], r["amount_cents"], r["installment"]) for r in pv["rows"]] == [
        ("Uber *Trip", 2345, ""),
        ("Loja Magazine", 15000, "2/6"),
    ]


def test_bad_file(client):
    card = _card(client)
    r = client.post("/api/invoices/preview", json={"card_id": card["id"], "file_name": "x.csv", "content_b64": _b64("a,b\n1,2\n")})
    assert r.status_code == 422 and "colunas" in r.json()["detail"]


def test_import_creates_month_expense_and_reimport_keeps_marks(client):
    card = _card(client)
    food = client.post("/api/categories", json={"name": "Comida"}).json()
    inv = _import(client, card, _preview(client, card, NUBANK_CSV))
    assert inv["summary"]["total_cents"] == 20890

    dec = client.get("/api/months/2026-12").json()
    fat = next(e for e in dec["entries"] if e["name"] == "Fatura Nubank")
    assert fat["expected_cents"] == 20890 and fat["due_date"] == "2026-12-10" and fat["account_id"] == card["account_id"]

    ifood = next(t for t in inv["transactions"] if t["description"].startswith("Ifood"))
    uber = next(t for t in inv["transactions"] if t["description"] == "Uber *Trip")
    client.patch(f"/api/card-transactions/{ifood['id']}", json={"category_id": food["id"]})
    inv = client.patch(f"/api/card-transactions/{uber['id']}", json={"reimbursable": True}).json()
    assert inv["summary"]["reimbursable_cents"] == 2345
    assert inv["summary"]["own_cents"] == 20890 - 2345

    # Reimportar (fatura atualizada, com uma compra a mais) mantém o que já foi marcado.
    pv = _preview(client, card, NUBANK_CSV + "2026-11-20,Padaria,12.00\n")
    inv = _import(client, card, pv)
    txs = {t["description"]: t for t in inv["transactions"]}
    assert txs["Ifood *Restaurante"]["category_id"] == food["id"]
    assert txs["Uber *Trip"]["reimbursable"] is True
    dec = client.get("/api/months/2026-12").json()
    fats = [e for e in dec["entries"] if e["name"] == "Fatura Nubank"]
    assert len(fats) == 1 and fats[0]["expected_cents"] == 20890 + 1200


def test_category_applies_to_same_store_and_is_suggested_next_time(client):
    card = _card(client)
    transp = client.post("/api/categories", json={"name": "Transporte"}).json()
    text = "date,title,amount\n2026-11-01,UBER *TRIP 123,10.00\n2026-11-02,Uber *Trip 456,20.00\n"
    inv = _import(client, card, _preview(client, card, text))
    first = inv["transactions"][0]
    inv = client.patch(f"/api/card-transactions/{first['id']}", json={"category_id": transp["id"]}).json()
    assert all(t["category_id"] == transp["id"] for t in inv["transactions"])
    pv = _preview(client, card, "date,title,amount\n2026-12-01,Uber *Trip 789,15.00\n", name="Nubank_2027-01-10.csv")
    assert pv["rows"][0]["category_id"] == transp["id"]


def test_delete_invoice_removes_unpaid_expense_and_protects_category(client):
    card = _card(client)
    cat = client.post("/api/categories", json={"name": "Comida"}).json()
    inv = _import(client, card, _preview(client, card, NUBANK_CSV))
    client.patch(f"/api/card-transactions/{inv['transactions'][0]['id']}", json={"category_id": cat["id"]})
    assert client.delete(f"/api/categories/{cat['id']}").status_code == 409
    assert client.delete(f"/api/cards/{card['id']}").status_code == 409
    assert client.delete(f"/api/invoices/{inv['id']}").status_code == 204
    dec = client.get("/api/months/2026-12").json()
    assert not any(e["name"] == "Fatura Nubank" for e in dec["entries"])
    assert client.get("/api/invoices", params={"ym": "2026-12"}).json() == []


def _cats(client, *names):
    return {n: client.post("/api/categories", json={"name": n}).json()["id"] for n in names}


def test_auto_classification_by_keywords_with_confidence(client):
    card = _card(client)
    c = _cats(client, "Comida", "Transporte", "Saúde")
    text = "date,title,amount\n2026-11-01,UBER *TRIP 123,10.00\n2026-11-02,DROGASIL 1234,30.00\n2026-11-03,LOJA DO ZE,5.00\n"
    pv = _preview(client, card, text)
    got = {r["description"]: (r["category_id"], r["confidence"]) for r in pv["rows"]}
    assert got["UBER *TRIP 123"][0] == c["Transporte"] and 0 < got["UBER *TRIP 123"][1] < 1
    assert got["DROGASIL 1234"][0] == c["Saúde"]
    assert got["LOJA DO ZE"] == (None, None)  # não sabe: fica sem categoria

    inv = _import(client, card, pv)
    uber = next(t for t in inv["transactions"] if t["description"].startswith("UBER"))
    assert uber["suggested_category_id"] == c["Transporte"] and uber["reviewed"] is False
    s = inv["summary"]
    assert s["suggested_count"] == 2 and s["checked_count"] == 0
    assert s["to_review_count"] == 3  # só palavra-chave ainda é confiança baixa, e a sem categoria


def test_corrections_teach_the_model_and_measure_accuracy(client):
    card = _card(client)
    c = _cats(client, "Comida", "Lazer")
    text = "date,title,amount\n2026-11-01,IFOOD *PIZZA,40.00\n2026-11-02,BAR DO ZECA,80.00\n2026-11-03,BAR DO ZECA,20.00\n"
    inv = _import(client, card, _preview(client, card, text))
    by = {t["description"]: t for t in inv["transactions"]}
    assert by["BAR DO ZECA"]["category_id"] == c["Comida"]  # "bar" na lista inicial é comida

    # Corrige uma compra do bar: a outra da mesma loja vai junto e as duas contam como conferidas.
    inv = client.patch(f"/api/card-transactions/{by['BAR DO ZECA']['id']}", json={"category_id": c["Lazer"]}).json()
    assert [t["category_id"] for t in inv["transactions"] if t["description"] == "BAR DO ZECA"] == [c["Lazer"]] * 2
    inv = client.post(f"/api/invoices/{inv['id']}/review-all").json()
    s = inv["summary"]
    assert (s["checked_count"], s["hits_count"], s["to_review_count"]) == (3, 1, 0)  # acertou o iFood, errou o bar 2x
    assert (s["model_checked_count"], s["model_hits_count"]) == (3, 1)

    # Na fatura seguinte o bar já vem como Lazer, com confiança alta, e não pede conferência.
    pv = _preview(client, card, "date,title,amount\n2026-12-02,BAR DO ZECA,50.00\n", name="Nubank_2027-01-10.csv")
    r = pv["rows"][0]
    assert r["category_id"] == c["Lazer"] and r["confidence"] >= 0.75
    inv2 = _import(client, card, pv)
    assert inv2["summary"]["to_review_count"] == 0


def test_confirm_single_suggestion_and_reimport_keeps_review(client):
    card = _card(client)
    c = _cats(client, "Transporte")
    text = "date,title,amount\n2026-11-01,UBER *TRIP,10.00\n"
    inv = _import(client, card, _preview(client, card, text))
    tx = inv["transactions"][0]
    inv = client.patch(f"/api/card-transactions/{tx['id']}", json={"reviewed": True}).json()
    assert inv["summary"]["hits_count"] == 1 and inv["summary"]["to_review_count"] == 0
    inv = _import(client, card, _preview(client, card, text + "2026-11-05,UBER *TRIP,12.00\n"))
    first = inv["transactions"][0]
    assert first["reviewed"] is True and first["category_id"] == c["Transporte"]
    # A compra nova da mesma loja aprende com a conferida.
    assert inv["transactions"][1]["confidence"] >= 0.75


def test_month_by_category_sums_monthly_and_cards_without_double_count(client):
    card = _card(client)
    c = _cats(client, "Comida", "Transporte")
    inv = _import(client, card, _preview(client, card, "date,title,amount\n2026-11-01,UBER *TRIP,10.00\n2026-11-02,IFOOD,40.00\n2026-11-03,UBER *TRIP,7.00\n"))
    client.patch(f"/api/card-transactions/{inv['transactions'][2]['id']}", json={"reimbursable": True})
    url = "/api/months/2026-12/entries"
    client.post(url, json={"name": "Feira", "expected_cents": 5000, "category_id": c["Comida"]})
    client.post(url, json={"name": "Padaria", "expected_cents": 900, "actual_cents": 1000, "category_id": c["Comida"]})
    client.post(url, json={"name": "Outro", "expected_cents": 300})
    client.post(url, json={"name": "Venda", "kind": "income", "expected_cents": 99900, "category_id": c["Comida"]})
    m = client.get("/api/months/2026-12").json()
    assert m["by_category"] == [
        {"category_id": c["Comida"], "cents": 10000, "monthly_cents": 6000, "card_cents": 4000},
        {"category_id": c["Transporte"], "cents": 1000, "monthly_cents": 0, "card_cents": 1000},
        {"category_id": None, "cents": 300, "monthly_cents": 300, "card_cents": 0},
    ]
    fat = next(e for e in m["entries"] if e["name"].startswith("Fatura"))
    assert fat["invoice_id"] == inv["id"]
    assert client.patch(f"/api/entries/{fat['id']}", json={"category_id": c["Comida"]}).status_code == 422


def test_recurring_category_applies_to_all_months(client):
    c = _cats(client, "Casa", "Lazer")
    body = {"name": "Luz", "default_amount_cents": 100}
    rec = client.post("/api/recurring", json=body).json()

    def luz(ym):
        return next(e for e in client.get(f"/api/months/{ym}").json()["entries"] if e["name"] == "Luz")

    nov, dec = luz("2026-11"), luz("2026-12")
    client.patch(f"/api/entries/{nov['id']}", json={"payment_date": "2026-11-05"})
    # Escolher na tabela de um mês vale para o item: cadastro, meses abertos e os próximos.
    r = client.patch(f"/api/entries/{dec['id']}", json={"category_id": c["Casa"]})
    assert r.json()["category_id"] == c["Casa"]
    assert client.get("/api/recurring").json()[0]["category_id"] == c["Casa"]
    assert [luz(ym)["category_id"] for ym in ("2026-11", "2026-12", "2027-01")] == [c["Casa"]] * 3
    # Pelo cadastro também.
    client.put(f"/api/recurring/{rec['id']}", json={**body, "category_id": c["Lazer"]})
    assert [luz(ym)["category_id"] for ym in ("2026-11", "2026-12", "2027-01")] == [c["Lazer"]] * 3
    assert client.delete(f"/api/categories/{c['Lazer']}").status_code == 409
    assert client.delete(f"/api/categories/{c['Casa']}").status_code == 204
    assert client.put(f"/api/recurring/{rec['id']}", json={**body, "category_id": 999}).status_code == 422
