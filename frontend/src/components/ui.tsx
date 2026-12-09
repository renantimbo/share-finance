import { useEffect, useRef, useState, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { CalendarDays, X, type LucideIcon } from 'lucide-react'
import { moneyInput, parseMoney } from '../format'

export function Modal({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])
  // Portal no <body>: assim o modal fica acima do cabeçalho e do menu inferior do celular.
  return createPortal(
    <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="modal" role="dialog" aria-modal="true" aria-label={title}>
        <div className="modal-head">
          <h2>{title}</h2>
          <button className="icon-btn" onClick={onClose} title="Fechar">
            <X size={18} />
          </button>
        </div>
        {children}
      </div>
    </div>,
    document.body,
  )
}

/** Campo de dinheiro: o usuário digita "1.234,56"; o valor sai em centavos. */
export function MoneyField({
  value,
  onChange,
  placeholder,
  autoFocus,
}: {
  value: number | null
  onChange: (cents: number | null) => void
  placeholder?: string
  autoFocus?: boolean
}) {
  const [text, setText] = useState(moneyInput(value))
  useEffect(() => {
    // Atualiza o texto se o valor mudar por fora (ex.: botão "= previsto").
    if (parseMoney(text) !== value) setText(moneyInput(value))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [value])
  return (
    <div className="money-field">
      <span>R$</span>
      <input
        inputMode="decimal"
        value={text}
        placeholder={placeholder ?? '0,00'}
        autoFocus={autoFocus}
        onChange={(e) => {
          setText(e.target.value)
          onChange(parseMoney(e.target.value))
        }}
        onBlur={() => setText(moneyInput(parseMoney(text)))}
      />
    </div>
  )
}

export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  return (
    <label className="field">
      <span className="field-label">{label}</span>
      {children}
      {hint && <span className="field-hint">{hint}</span>}
    </label>
  )
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="empty">{children}</div>
}

type Tone = 'pos' | 'neg' | 'brand' | 'warn'

/** Card de resumo com ícone, valor grande e (opcional) barra de progresso. */
export function StatCard({
  label,
  value,
  sub,
  icon: Icon,
  tone,
  valueTone,
  progress,
}: {
  label: string
  value: ReactNode
  sub?: ReactNode
  icon: LucideIcon
  tone: Tone
  valueTone?: 'pos' | 'neg'
  progress?: number
}) {
  return (
    <div className={`card tone-${tone}`}>
      <div className="card-top">
        <span className="card-label">{label}</span>
        <span className="card-icon">
          <Icon size={18} />
        </span>
      </div>
      <strong className={valueTone}>{value}</strong>
      {progress != null && (
        <span className="card-progress">
          <span style={{ width: `${Math.max(0, Math.min(100, progress * 100))}%` }} />
        </span>
      )}
      {sub && <span className="card-sub">{sub}</span>}
    </div>
  )
}

export function Loading() {
  return (
    <div className="loading">
      <span className="spinner" /> Carregando…
    </div>
  )
}

/** Escolhe um dia do mês (1–31) num calendário compacto. Usado no vencimento dos recorrentes. */
export function DayPicker({ value, onChange }: { value: number | null; onChange: (day: number | null) => void }) {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  const popRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    popRef.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
    const onDown = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && setOpen(false)
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.stopPropagation()
        setOpen(false)
      }
    }
    document.addEventListener('mousedown', onDown)
    window.addEventListener('keydown', onKey, true)
    return () => {
      document.removeEventListener('mousedown', onDown)
      window.removeEventListener('keydown', onKey, true)
    }
  }, [open])

  const pick = (day: number | null) => {
    onChange(day)
    setOpen(false)
  }

  return (
    <div className="day-picker" ref={ref}>
      <button type="button" className={`day-picker-btn${value ? '' : ' empty'}`} onClick={() => setOpen((o) => !o)}>
        <CalendarDays size={16} />
        {value ? `Dia ${value}` : 'Escolher dia'}
      </button>
      {open && (
        <div className="day-picker-pop" ref={popRef} role="dialog" aria-label="Dia do vencimento">
          <div className="day-grid">
            {Array.from({ length: 31 }, (_, i) => i + 1).map((d) => (
              <button type="button" key={d} className={d === value ? 'on' : ''} onClick={() => pick(d)}>
                {d}
              </button>
            ))}
          </div>
          <div className="day-picker-foot">
            <span className="muted small">Em meses mais curtos, vence no último dia.</span>
            {value != null && (
              <button type="button" className="btn small ghost" onClick={() => pick(null)}>
                Sem vencimento
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
