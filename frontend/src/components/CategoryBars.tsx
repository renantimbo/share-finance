// Gastos do mês por categoria: despesas do controle mensal somadas às compras do cartão.
import { PieChart } from 'lucide-react'
import type { CategoryTotal } from '../api'
import { useCatalog } from '../catalog'
import { money } from '../format'

const NO_COLOR = '#c3ccc9'

export default function CategoryBars({ totals }: { totals: CategoryTotal[] }) {
  const { category } = useCatalog()
  const max = Math.max(1, ...totals.map((c) => c.cents))
  return (
    <section className="block">
      <div className="block-head">
        <div className="block-title">
          <span className="block-icon tone-brand">
            <PieChart size={18} />
          </span>
          <div>
            <h2>Gastos por categoria</h2>
            <p className="muted small">
              Mensal + compras do cartão, sem as reembolsáveis. Usa o valor real ou, se não houver, o previsto.
            </p>
          </div>
        </div>
      </div>
      {totals.length === 0 ? (
        <p className="muted">Sem gastos neste mês ainda.</p>
      ) : (
        <ul className="bars">
          {totals.map((c) => {
            const cat = category(c.category_id)
            return (
              <li key={c.category_id ?? 'none'} className="bars-cat">
                <span className="bar-label">
                  <i className="dot" style={{ background: cat?.color ?? NO_COLOR }} />
                  {cat?.name ?? 'Sem categoria'}
                </span>
                <span className="bar-track">
                  <span
                    className="bar-fill"
                    style={{ width: `${Math.max(0, (c.cents / max) * 100)}%`, background: cat?.color ?? NO_COLOR }}
                  />
                </span>
                <span className="num">{money(c.cents)}</span>
                <small className="bar-split muted">
                  Mensal {money(c.monthly_cents)} · Cartões {money(c.card_cents)}
                </small>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}
