// Campo de data no formato brasileiro (dd/mm), com calendário em português.
// O campo de data nativo do navegador segue o idioma do navegador (ex.: mm/dd/aaaa), por isso este.
import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { todayIso } from '../format'

const MONTHS = ['Janeiro', 'Fevereiro', 'Março', 'Abril', 'Maio', 'Junho', 'Julho', 'Agosto', 'Setembro', 'Outubro', 'Novembro', 'Dezembro']
const WEEK = ['D', 'S', 'T', 'Q', 'Q', 'S', 'S']

const pad = (n: number) => String(n).padStart(2, '0')
const iso = (y: number, m: number, d: number) => `${y}-${pad(m)}-${pad(d)}`
const daysIn = (y: number, m: number) => new Date(y, m, 0).getDate()

/** "2026-12-10" -> "10/12" */
export const ddmm = (v: string | null) => (v ? `${v.slice(8, 10)}/${v.slice(5, 7)}` : '')
/** "2026-12-10" -> "10/12/2026" */
const full = (v: string) => `${v.slice(8, 10)}/${v.slice(5, 7)}/${v.slice(0, 4)}`

/**
 * Lê o que foi digitado: "10", "10/12", "10/12/26" ou "10/12/2026".
 * Sem ano, usa o ano que deixa a data mais perto do mês de referência (ex.: 05/01 num lançamento de dezembro vira janeiro do ano seguinte).
 * Devolve undefined se for inválido; null se vazio.
 */
export function parseBrDate(text: string, refYm: string): string | null | undefined {
  if (!text.trim()) return null
  if (/[^\d\s/.-]/.test(text)) return undefined
  const parts = text.trim().split(/\D+/).filter(Boolean).map(Number)
  if (!parts.length) return undefined
  const [ry, rm] = refYm.split('-').map(Number)
  const [d, m = rm, yRaw] = parts
  if (parts.length > 3 || m < 1 || m > 12) return undefined
  let y: number
  if (yRaw != null) y = yRaw < 100 ? 2000 + yRaw : yRaw
  else {
    const ref = ry * 12 + rm
    y = [ry - 1, ry, ry + 1].reduce((best, c) => (Math.abs(c * 12 + m - ref) < Math.abs(best * 12 + m - ref) ? c : best))
  }
  if (d < 1 || d > daysIn(y, m)) return undefined
  return iso(y, m, d)
}

export function DateInput({
  value,
  onCommit,
  refYm,
  className = '',
  label,
  placeholder = 'dd/mm',
}: {
  value: string | null
  /** Chamado quando a data muda de fato (ao escolher no calendário, sair do campo ou Enter). */
  onCommit: (iso: string | null) => void
  /** Mês (AAAA-MM) usado quando a data está vazia ou digitada sem mês/ano. */
  refYm: string
  className?: string
  label: string
  placeholder?: string
}) {
  const [text, setText] = useState(ddmm(value))
  const [open, setOpen] = useState(false)
  const [view, setView] = useState(() => (value ?? `${refYm}-01`).slice(0, 7))
  const [invalid, setInvalid] = useState(false)
  const wrap = useRef<HTMLSpanElement>(null)
  const input = useRef<HTMLInputElement>(null)
  // Depois de escolher no calendário, o blur seguinte não deve salvar de novo.
  const skipBlur = useRef(false)

  useEffect(() => {
    if (document.activeElement !== input.current) setText(ddmm(value))
  }, [value])

  useEffect(() => {
    if (!open) return
    const onDown = (e: MouseEvent) => {
      if (wrap.current && !wrap.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', onDown)
    return () => document.removeEventListener('mousedown', onDown)
  }, [open])

  const finish = (next: string | null) => {
    setInvalid(false)
    setText(ddmm(next))
    setOpen(false)
    if (next !== value) onCommit(next)
  }

  const commitText = () => {
    const parsed = parseBrDate(text, refYm)
    if (parsed === undefined) {
      // Data inválida: avisa rapidamente e volta ao valor anterior.
      setInvalid(true)
      setTimeout(() => setInvalid(false), 1200)
      setText(ddmm(value))
      setOpen(false)
      return
    }
    finish(parsed)
  }

  const onKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter') {
      e.preventDefault()
      input.current?.blur()
    } else if (e.key === 'Escape') {
      e.stopPropagation()
      setText(ddmm(value))
      setOpen(false)
      skipBlur.current = true
      requestAnimationFrame(() => input.current?.blur())
    }
  }

  const pick = (v: string | null) => {
    skipBlur.current = true
    finish(v)
    // Sai do campo sem salvar de novo no blur (o texto já bate com o valor).
    requestAnimationFrame(() => input.current?.blur())
  }

  const [vy, vm] = view.split('-').map(Number)
  const shift = (delta: number) => {
    const idx = vy * 12 + (vm - 1) + delta
    setView(`${Math.floor(idx / 12)}-${pad((idx % 12) + 1)}`)
  }
  const first = new Date(vy, vm - 1, 1).getDay()
  const cells: (number | null)[] = [...Array(first).fill(null), ...Array.from({ length: daysIn(vy, vm) }, (_, i) => i + 1)]
  const today = todayIso()

  return (
    <span className={`date-input ${className}`} ref={wrap}>
      <input
        ref={input}
        className={`${className.includes('cell') ? 'cell-input' : ''} date-text${invalid ? ' invalid' : ''}`}
        aria-label={label}
        title={value ? full(value) : undefined}
        inputMode="numeric"
        placeholder={placeholder}
        value={text}
        onFocus={(e) => {
          setView((value ?? `${refYm}-01`).slice(0, 7))
          setOpen(true)
          const el = e.currentTarget
          requestAnimationFrame(() => el.select())
        }}
        onChange={(e) => setText(e.target.value)}
        onBlur={() => {
          // Clique dentro do calendário não deve salvar o texto digitado pela metade.
          requestAnimationFrame(() => {
            if (skipBlur.current) {
              skipBlur.current = false
              return
            }
            if (wrap.current?.contains(document.activeElement)) return
            if (text !== ddmm(value)) commitText()
            else setOpen(false)
          })
        }}
        onKeyDown={onKey}
      />
      {open && (
        <span className="date-pop" role="dialog" aria-label={label} onMouseDown={(e) => e.preventDefault()}>
          <span className="date-pop-head">
            <button type="button" className="icon-btn" onClick={() => shift(-1)} title="Mês anterior">
              <ChevronLeft size={16} />
            </button>
            <strong>
              {MONTHS[vm - 1]} {vy}
            </strong>
            <button type="button" className="icon-btn" onClick={() => shift(1)} title="Próximo mês">
              <ChevronRight size={16} />
            </button>
          </span>
          <span className="date-grid">
            {WEEK.map((w, i) => (
              <span key={i} className="date-week">
                {w}
              </span>
            ))}
            {cells.map((d, i) => {
              if (d == null) return <span key={`e${i}`} />
              const v = iso(vy, vm, d)
              return (
                <button
                  type="button"
                  key={v}
                  className={`${v === value ? 'on' : ''}${v === today ? ' today' : ''}`}
                  onClick={() => pick(v)}
                >
                  {d}
                </button>
              )
            })}
          </span>
          <span className="date-pop-foot">
            <button type="button" className="btn small ghost" onClick={() => pick(today)}>
              Hoje
            </button>
            {value && (
              <button type="button" className="btn small ghost" onClick={() => pick(null)}>
                Limpar
              </button>
            )}
          </span>
        </span>
      )}
    </span>
  )
}
