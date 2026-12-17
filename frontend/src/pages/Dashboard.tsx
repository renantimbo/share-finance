import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, BarChart3, CircleCheck, PiggyBank, TrendingDown, TrendingUp } from 'lucide-react'
import { api, type MonthData } from '../api'
import CategoryBars from '../components/CategoryBars'
import { Loading, StatCard } from '../components/ui'
import { currentYm, money, monthLabel } from '../format'

function greeting() {
  const h = new Date().getHours()
  if (h < 12) return 'Bom dia'
  if (h < 18) return 'Boa tarde'
  return 'Boa noite'
}

// Versão inicial: resumo do mês atual, gastos por categoria e maiores despesas.
// Evolução e reembolsos vêm nas próximas etapas.
export default function Dashboard({ firstName }: { firstName: string }) {
  const ym = currentYm()
  const [data, setData] = useState<MonthData | null>(null)

  useEffect(() => {
    api.months.get(ym).then(setData).catch(() => undefined)
  }, [ym])

  const topExpenses = useMemo(
    () =>
      (data?.entries ?? [])
        .filter((e) => e.kind === 'expense')
        .map((e) => ({ id: e.id, name: e.name, cents: e.actual_cents ?? e.expected_cents }))
        .sort((a, b) => b.cents - a.cents)
        .slice(0, 10),
    [data],
  )

  const max = topExpenses[0]?.cents ?? 0
  const s = data?.summary
  const paidRatio = s && s.expense.expected_cents > 0 ? s.expense.actual_cents / s.expense.expected_cents : 0

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <p className="eyebrow">
            {greeting()}, {firstName}
          </p>
          <h1>{monthLabel(ym)}</h1>
        </div>
        <Link className="btn glass" to="/mensal">
          Abrir controle mensal <ArrowRight size={16} />
        </Link>
      </div>
      {!data && <Loading />}
      {s && (
        <section className="cards">
          <StatCard label="Receitas previstas" icon={TrendingUp} tone="pos" valueTone="pos" value={money(s.income.expected_cents)} />
          <StatCard label="Despesas previstas" icon={TrendingDown} tone="neg" valueTone="neg" value={money(s.expense.expected_cents)} />
          <StatCard
            label="Saldo previsto"
            icon={PiggyBank}
            tone="brand"
            valueTone={s.balance_expected_cents >= 0 ? 'pos' : 'neg'}
            value={money(s.balance_expected_cents)}
          />
          <StatCard
            label="Já pago"
            icon={CircleCheck}
            tone="warn"
            value={money(s.expense.actual_cents)}
            progress={paidRatio}
            sub={`${Math.round(paidRatio * 100)}% do previsto · ${s.expense.pending_count} a pagar`}
          />
        </section>
      )}
      {data && <CategoryBars totals={data.by_category} />}
      {data && (
        <section className="block">
          <div className="block-head">
            <div className="block-title">
              <span className="block-icon tone-neg">
                <BarChart3 size={18} />
              </span>
              <div>
                <h2>Maiores despesas do mês</h2>
                <p className="muted small">Usa o valor real quando já foi pago; senão, o previsto.</p>
              </div>
            </div>
          </div>
          {topExpenses.length === 0 ? (
            <p className="muted">Sem despesas neste mês ainda.</p>
          ) : (
            <ol className="bars">
              {topExpenses.map(({ id, name, cents }, i) => (
                <li key={id}>
                  <span className="bar-rank">{i + 1}</span>
                  <span className="bar-label">{name}</span>
                  <span className="bar-track">
                    <span className="bar-fill" style={{ width: `${max ? (cents / max) * 100 : 0}%` }} />
                  </span>
                  <span className="num">{money(cents)}</span>
                </li>
              ))}
            </ol>
          )}
        </section>
      )}
    </div>
  )
}
