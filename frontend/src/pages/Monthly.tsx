import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  AlertTriangle,
  ArrowDownLeft,
  ArrowUpRight,
  Check,
  ChevronLeft,
  ChevronRight,
  PiggyBank,
  Plus,
  RefreshCw,
  Repeat,
  Trash2,
  TrendingDown,
  TrendingUp,
} from 'lucide-react'
import { api, type Entry, type EntryInput, type Kind, type MonthData } from '../api'
import { useCatalog } from '../catalog'
import CategoryBars from '../components/CategoryBars'
import EntryForm from '../components/EntryForm'
import { InlineDate, InlineMoney, InlineSelect, InlineText } from '../components/Inline'
import { Empty, Loading, StatCard } from '../components/ui'
import { currentYm, entryStatus, money, monthLabel, shiftYm, todayIso } from '../format'

const ratio = (a: number, b: number) => (b > 0 ? a / b : 0)

const STATUS_LABEL = {
  expense: { paid: 'Pago', pending: 'A pagar', overdue: 'Atrasado' },
  income: { paid: 'Recebido', pending: 'A receber', overdue: 'Atrasado' },
}

type Creating = { kind: Kind } | null

export default function Monthly() {
  const params = useParams()
  const navigate = useNavigate()
  const ym = params.ym && /^\d{4}-\d{2}$/.test(params.ym) ? params.ym : currentYm()
  const { recurring, reload } = useCatalog()
  const [data, setData] = useState<MonthData | null>(null)
  const [error, setError] = useState('')
  const [creating, setCreating] = useState<Creating>(null)
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    setError('')
    try {
      setData(await api.months.get(ym))
    } catch (err) {
      setError((err as Error).message)
    }
  }, [ym])

  useEffect(() => {
    setData(null)
    load()
  }, [load])

  const go = (delta: number) => navigate(`/mensal/${shiftYm(ym, delta)}`)

  const run = async (fn: () => Promise<unknown>) => {
    setBusy(true)
    try {
      await fn()
      await load()
    } catch (err) {
      alert((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const sync = () => run(async () => setData(await api.months.syncRecurring(ym)))
  // Sem previsto (0), o valor real fica vazio para ser preenchido, em vez de virar R$ 0,00.
  const quickPay = (e: Entry) =>
    run(() =>
      api.entries.update(e.id, { payment_date: todayIso(), actual_cents: e.actual_cents ?? (e.expected_cents || null) }),
    )
  const remove = (e: Entry) => {
    if (confirm(`Excluir "${e.name}" de ${monthLabel(ym)}?`)) run(() => api.entries.remove(e.id))
  }
  const create = async (form: EntryInput) => {
    await api.months.createEntry(ym, form)
    await load()
  }
  // Edição direto na tabela: salva só o campo alterado e recarrega o mês (totais e status).
  const patch = async (e: Entry, data: Partial<EntryInput>) => {
    try {
      await api.entries.update(e.id, data)
      // A categoria do recorrente muda também no cadastro.
      if ('category_id' in data && e.recurring_item_id != null) await reload()
    } catch (err) {
      alert((err as Error).message)
      throw err
    } finally {
      await load()
    }
  }

  const s = data?.summary
  const activeRecurring = recurring.filter((r) => r.active).length
  const missingRecurring =
    data?.generated && activeRecurring > 0
      ? recurring.filter((r) => r.active && !data.entries.some((e) => e.recurring_item_id === r.id)).length
      : 0

  return (
    <div className="page">
      <div className="page-head">
        <div className="month-nav">
          <button className="icon-btn" onClick={() => go(-1)} title="Mês anterior">
            <ChevronLeft />
          </button>
          <h1>{monthLabel(ym)}</h1>
          <button className="icon-btn" onClick={() => go(1)} title="Próximo mês">
            <ChevronRight />
          </button>
          {ym !== currentYm() && (
            <Link className="btn small glass" to="/mensal">
              Hoje
            </Link>
          )}
        </div>
        {data?.generated && (
          <div className="toolbar">
            {missingRecurring > 0 && (
              <button className="btn glass" onClick={sync} disabled={busy} title="Adiciona os recorrentes ativos que não estão neste mês">
                <RefreshCw size={16} /> Recorrentes faltando ({missingRecurring})
              </button>
            )}
            <button className="btn glass" onClick={() => setCreating({ kind: 'income' })}>
              <Plus size={16} /> Receita
            </button>
            <button className="btn primary" onClick={() => setCreating({ kind: 'expense' })}>
              <Plus size={16} /> Despesa
            </button>
          </div>
        )}
      </div>

      {error && <p className="alert">{error}</p>}
      {!data && !error && <Loading />}

      {data && !data.generated && (
        <Empty>
          <p>{monthLabel(ym)} ainda não foi aberto.</p>
          <button className="btn primary" onClick={sync} disabled={busy}>
            Gerar mês com os recorrentes
          </button>
        </Empty>
      )}

      {data && s && data.generated && (
        <>
          <section className="cards">
            <StatCard
              label="Receitas"
              icon={TrendingUp}
              tone="pos"
              valueTone="pos"
              value={money(s.income.actual_cents)}
              progress={ratio(s.income.actual_cents, s.income.expected_cents)}
              sub={`previsto ${money(s.income.expected_cents)}`}
            />
            <StatCard
              label="Despesas"
              icon={TrendingDown}
              tone="neg"
              valueTone="neg"
              value={money(s.expense.actual_cents)}
              progress={ratio(s.expense.actual_cents, s.expense.expected_cents)}
              sub={`previsto ${money(s.expense.expected_cents)}`}
            />
            <StatCard
              label="Saldo"
              icon={PiggyBank}
              tone="brand"
              valueTone={s.balance_actual_cents >= 0 ? 'pos' : 'neg'}
              value={money(s.balance_actual_cents)}
              sub={`previsto ${money(s.balance_expected_cents)}`}
            />
            <StatCard
              label="Contas a pagar"
              icon={AlertTriangle}
              tone="warn"
              value={s.expense.pending_count}
              sub={
                <span className={s.expense.overdue_count ? 'neg' : undefined}>
                  {s.expense.overdue_count ? `${s.expense.overdue_count} atrasada(s)` : 'nenhuma atrasada'}
                </span>
              }
            />
          </section>

          {data.entries.length === 0 && (
            <Empty>
              <p>Nenhum lançamento neste mês.</p>
              {activeRecurring === 0 && (
                <p className="muted">
                  Cadastre os itens que se repetem (aluguel, luz, salário…) em <Link to="/cadastros">Cadastros</Link> e
                  eles entram sozinhos nos próximos meses.
                </p>
              )}
            </Empty>
          )}

          {(['income', 'expense'] as const).map((kind) => {
            const rows = data.entries.filter((e) => e.kind === kind)
            if (!rows.length) return null
            return (
              <EntryTable
                key={kind}
                kind={kind}
                rows={rows}
                busy={busy}
                onPatch={patch}
                onPay={quickPay}
                onDelete={remove}
              />
            )
          })}

          {data.entries.length > 0 && <CategoryBars totals={data.by_category} />}
        </>
      )}

      {creating && <EntryForm kind={creating.kind} ym={ym} onSave={create} onClose={() => setCreating(null)} />}
    </div>
  )
}

function EntryTable({
  kind,
  rows,
  busy,
  onPatch,
  onPay,
  onDelete,
}: {
  kind: Kind
  rows: Entry[]
  busy: boolean
  onPatch: (e: Entry, data: Partial<EntryInput>) => Promise<void>
  onPay: (e: Entry) => void
  onDelete: (e: Entry) => void
}) {
  const { accounts, categories } = useCatalog()
  const isIncome = kind === 'income'
  const total = rows.reduce((acc, e) => acc + (e.actual_cents ?? e.expected_cents), 0)
  const done = rows.filter((e) => entryStatus(e) === 'paid').length
  const Icon = isIncome ? ArrowDownLeft : ArrowUpRight
  const catOptions = categories
    .filter((c) => c.active || rows.some((e) => e.category_id === c.id))
    .map((c) => ({ value: c.id, label: c.name, color: c.color }))
  const paidLabel = isIncome ? 'Recebido em' : 'Pago em'
  return (
    <section className="block">
      <div className="block-head">
        <div className="block-title">
          <span className={`block-icon tone-${isIncome ? 'pos' : 'neg'}`}>
            <Icon size={18} />
          </span>
          <div>
            <h2>{isIncome ? 'Receitas' : 'Despesas'}</h2>
            <p className="muted small">
              {done} de {rows.length} {isIncome ? 'recebida(s)' : 'paga(s)'} · clique num campo para editar
            </p>
          </div>
        </div>
        <strong className={`block-total ${isIncome ? 'pos' : 'neg'}`}>{money(total)}</strong>
      </div>
      <div className={`table editable${isIncome ? '' : ' with-cat'}`}>
        <div className="tr th">
          <span>Status</span>
          <span>Descrição</span>
          {!isIncome && <span>Categoria</span>}
          <span>Vencimento</span>
          <span className="num">Previsto</span>
          <span className="num">Real</span>
          <span>{paidLabel}</span>
          <span>Conta</span>
          <span />
        </div>
        {rows.map((e) => {
          const st = entryStatus(e)
          const diff = e.actual_cents != null && e.expected_cents > 0 ? e.actual_cents - e.expected_cents : 0
          const save = (data: Partial<EntryInput>) => onPatch(e, data)
          const accOptions = accounts
            .filter((a) => a.active || a.id === e.account_id)
            .map((a) => ({ value: a.id, label: a.name, color: a.color }))
          return (
            <div className={`tr status-${st}`} key={e.id}>
              <span data-label="Status">
                <span className={`pill ${st}`}>{STATUS_LABEL[kind][st]}</span>
              </span>
              <span className="desc">
                <span className="name-row">
                  <InlineText
                    label="Descrição"
                    className="cell-name"
                    value={e.name}
                    required
                    onSave={(name) => save({ name })}
                  />
                  {e.recurring_item_id != null && (
                    <span className="recurring-tag" title="Recorrente: vem do cadastro e se repete todo mês">
                      <Repeat size={13} />
                    </span>
                  )}
                </span>
                <InlineText
                  label="Observação"
                  className={`cell-note${e.notes ? '' : ' blank'}`}
                  value={e.notes}
                  placeholder="+ observação"
                  onSave={(notes) => save({ notes })}
                />
              </span>
              {!isIncome && (
                <span data-label="Categoria">
                  {e.invoice_id != null ? (
                    <Link className="cat-by-purchase" to={`/cartoes/${e.ym}`} title="A fatura é categorizada por compra, em Cartões">
                      por compra
                    </Link>
                  ) : (
                    <InlineSelect
                      label="Categoria"
                      value={e.category_id}
                      options={catOptions}
                      onSave={(category_id) => save({ category_id })}
                    />
                  )}
                </span>
              )}
              <span data-label="Vencimento">
                <InlineDate label="Vencimento" refYm={e.ym} value={e.due_date} onSave={(due_date) => save({ due_date })} />
              </span>
              <span data-label="Previsto" className="num">
                <InlineMoney
                  label="Previsto"
                  value={e.expected_cents || null}
                  onSave={(c) => save({ expected_cents: c ?? 0 })}
                />
              </span>
              <span data-label="Real" className="num">
                <InlineMoney label="Real" value={e.actual_cents} onSave={(actual_cents) => save({ actual_cents })} />
                {diff !== 0 && (
                  <small className={(diff > 0) !== isIncome ? 'neg' : 'pos'}>
                    {diff > 0 ? '+' : '−'}
                    {money(Math.abs(diff))}
                  </small>
                )}
              </span>
              <span data-label={paidLabel}>
                <InlineDate
                  label={paidLabel}
                  refYm={e.ym}
                  value={e.payment_date}
                  onSave={(payment_date) => save({ payment_date })}
                />
              </span>
              <span data-label="Conta">
                <InlineSelect
                  label="Conta"
                  value={e.account_id}
                  options={accOptions}
                  onSave={(account_id) => save({ account_id })}
                />
              </span>
              <span className="actions">
                {st !== 'paid' && (
                  <button
                    className="icon-btn ok"
                    disabled={busy}
                    title={isIncome ? 'Marcar como recebido hoje' : 'Marcar como pago hoje'}
                    onClick={() => onPay(e)}
                  >
                    <Check size={18} />
                  </button>
                )}
                <button className="icon-btn danger" disabled={busy} title="Excluir" onClick={() => onDelete(e)}>
                  <Trash2 size={16} />
                </button>
              </span>
            </div>
          )
        })}
      </div>
    </section>
  )
}
