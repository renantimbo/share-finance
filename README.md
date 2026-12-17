# Share Finance

Controle financeiro do casal: contas do mês (previsto x real), receitas e faturas de cartão (Nubank e C6), com
separação do que é reembolso da empresa.

```
backend/    FastAPI + SQLAlchemy + Alembic + SQLite   (porta 8001)
frontend/   React + Vite + TypeScript                 (porta 5173 em dev)
deploy/     Nginx, systemd e script de backup da VPS
```

- **Login:** Google, liberado só para os e-mails em `ALLOWED_EMAILS`. Os dois usuários veem e editam os mesmos dados.
- **Sessão:** cookie HttpOnly. Front e API ficam no mesmo domínio (proxy do Vite em dev, Nginx em produção), então
  não há CORS.
- **Dinheiro** é gravado em centavos (inteiro). **Meses** são `AAAA-MM`.

## Como o mês funciona

- Os **itens recorrentes** (aluguel, luz, internet, salário…) ficam em *Cadastros*.
- Ao abrir um mês pela primeira vez (até o mês que vem), ele é **gerado** com os recorrentes ativos. O valor
  previsto e a conta vêm do mês anterior; se o item nunca apareceu, vêm do valor padrão do cadastro.
- Depois de gerado, o mês fica salvo e é editável: dá para mudar valores, apagar itens ou adicionar avulsos.
  Itens apagados não voltam sozinhos. O botão *Recorrentes faltando* recoloca os que faltarem.
- As **categorias** (Comida, Lazer, Estudo…) valem para as despesas do mês e para as compras do cartão, e os
  *Gastos por categoria* somam as duas. A despesa "Fatura <cartão>" não tem categoria nem entra nessa soma: contam
  as compras dela, sem as reembolsáveis. No recorrente, a categoria vale para o item em todos os meses.
- Status: **pago** quando tem data de pagamento; **atrasado** quando venceu e não foi pago; senão **a pagar**.

## Rodar localmente

Pré-requisitos: Python 3.12+ e Node 22+.

```bash
# backend
cd backend
python -m venv venv
venv\Scripts\activate            # Linux/Mac: source venv/bin/activate
pip install -r requirements-dev.txt
copy .env.example .env           # Linux/Mac: cp; para testar sem Google, ponha DEV_LOGIN=1
alembic upgrade head             # cria/atualiza o banco
python main.py                   # http://127.0.0.1:8001  (docs em /api/docs)

# frontend (outro terminal)
cd frontend
npm install
npm run dev                      # http://localhost:5173
```

Testes: `cd backend && python -m pytest -q` · Typecheck/build: `cd frontend && npm run build`

## Login com Google

No [Google Cloud Console](https://console.cloud.google.com/apis/credentials), dá para reaproveitar o cliente OAuth
"Aplicativo da Web" do affiliate-controller. Em **URIs de redirecionamento autorizados**, adicione:

- `http://localhost:5173/api/auth/google/callback` (dev)
- `https://share.adyrenan.online/api/auth/google/callback` (produção)

Como `adyrenan.online` é outro domínio, inclua também `adyrenan.online` em **Tela de consentimento OAuth → Domínios
autorizados**. A tela de login do Google mostra o nome do app do projeto (hoje o do affiliate-controller); se
quiser que apareça "Share Finance", crie um projeto/cliente OAuth separado.

No `backend/.env`, preencha `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` e `ALLOWED_EMAILS=email1,email2`.

## Primeira instalação na VPS (uma vez)

Segue o mesmo padrão do affiliate-controller (`/home/renan/apps`, systemd e Nginx).

```bash
# 1. DNS: registro A  share.adyrenan.online -> IP da VPS (no painel onde o domínio adyrenan.online está registrado)

# 2. Código. A VPS precisa de acesso ao repositório, como já tem para o affiliate-controller.
cd /home/renan/apps
git clone git@github.com:renantimbo/share-finance.git
cd share-finance/backend
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
cp .env.example .env && nano .env    # Google, ALLOWED_EMAILS, OAUTH_REDIRECT_URI/FRONTEND_URL de produção, DEV_LOGIN=0
./venv/bin/alembic upgrade head
mkdir -p ../frontend/dist

# 3. Confirme que a porta 8001 está livre
ss -ltnp | grep 8001 || echo livre

# 4. Serviço
sudo cp ../deploy/share-finance.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now share-finance
curl http://127.0.0.1:8001/api/health

# 5. Nginx + HTTPS
sudo cp ../deploy/nginx-share.adyrenan.online.conf /etc/nginx/sites-available/share.adyrenan.online
sudo ln -s /etc/nginx/sites-available/share.adyrenan.online /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d share.adyrenan.online

# 6. Backup diário (03:15), guardando 60 dias em /home/renan/backups/share-finance
chmod +x ../deploy/backup.sh
(crontab -l; echo "15 3 * * * /home/renan/apps/share-finance/deploy/backup.sh") | crontab -
```

O deploy roda `sudo systemctl restart share-finance` sem senha. Se o sudoers só libera o `affiliate-backend`,
inclua também `share-finance` (`sudo visudo -f /etc/sudoers.d/<arquivo existente>`).

## Deploy automático

A cada push na `main`, o GitHub Actions (`.github/workflows/deploy.yml`) roda os testes e o build. Depois ele faz
`git pull` na VPS, instala as dependências, faz backup do banco, roda `alembic upgrade head`, reinicia o serviço e
envia o `dist` do frontend.

Secrets do repositório (os mesmos do affiliate-controller): `VPS_HOST`, `VPS_USER`, `VPS_SSH_KEY`.

## Mudando o banco

```bash
cd backend
# edite app/models.py, depois:
alembic revision --autogenerate -m "descrição"
alembic upgrade head
```

## Cartões

- Cadastre os cartões em *Cadastros* (banco, dia de vencimento, conta que paga, cor).
- Em *Cartões*, importe a fatura em OFX ou CSV. Ela vira a despesa "Fatura <cartão>" no mês do vencimento.
- **Classificação automática** (`backend/app/classifier.py`): Naive Bayes em Python puro, treinado a cada importação
  com as compras já classificadas, mais uma lista inicial de palavras-chave. Cada compra recebe categoria e
  confiança; as de confiança baixa vão para o filtro *Conferir*. Correções pesam mais no treino seguinte.
  Não usa serviço externo nem modelo pesado (a VPS tem 1 núcleo e 4 GB).

## Próximas etapas

1. **Reembolsos:** agrupar as compras reembolsáveis num *pedido de reembolso* (o pacote de comprovantes enviado à
   empresa). O pedido fica pendente até a empresa pagar, quando é ligado à receita recebida.
2. **Dashboards:** evolução mensal, "gasto real nosso" e reembolsos a receber.
3. **Celular/tablet:** PWA instalável.
