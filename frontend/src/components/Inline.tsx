// Campos de edição direto na tabela: parecem texto, viram campo ao clicar
// e salvam ao sair do campo (ou Enter). Esc desfaz o que foi digitado.
import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { textOn } from '../colors'
import { DateInput } from './DateInput'
import { moneyInput, parseMoney } from '../format'

type SaveState = '' | 'saving' | 'saved' | 'error'

/** Executa o salvamento e devolve o estado visual da célula (salvando / salvo / erro). */
function useSaver() {
  const [state, setState] = useState<SaveState>('')
  const timer = useRef<number>(undefined)
  useEffect(() => () => window.clearTimeout(timer.current), [])
  const run = async (fn: () => Promise<void>) => {
    window.clearTimeout(timer.current)
    setState('saving')
    try {
      await fn()
      setState('saved')
      timer.current = window.setTimeout(() => setState(''), 900)
    } catch {
      setState('error')
      timer.current = window.setTimeout(() => setState(''), 1500)
    }
  }
  return [state, run] as const
}

function keys(onCancel: () => void) {
  return (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter') e.currentTarget.blur()
    if (e.key === 'Escape') {
      e.stopPropagation()
      onCancel()
      // Espera o React desfazer o texto antes de sair do campo, para o blur não salvar.
      const el = e.currentTarget
      requestAnimationFrame(() => el.blur())
    }
  }
}

export function InlineText({
  value,
  onSave,
  placeholder,
  required,
  className = '',
  label,
}: {
  value: string
  onSave: (v: string) => Promise<void>
  placeholder?: string
  required?: boolean
  className?: string
  label: string
}) {
  const [text, setText] = useState(value)
  const [state, run] = useSaver()
  useEffect(() => setText(value), [value])

  const commit = () => {
    const v = text.trim()
    if (v === value) return
    if (required && !v) return setText(value)
    run(() => onSave(v))
  }

  return (
    <input
      className={`cell-input ${className} ${state}`}
      aria-label={label}
      value={text}
      placeholder={placeholder}
      maxLength={150}
      onChange={(e) => setText(e.target.value)}
      onBlur={commit}
      onKeyDown={keys(() => setText(value))}
    />
  )
}

export function InlineMoney({
  value,
  onSave,
  placeholder = '—',
  label,
}: {
  value: number | null
  onSave: (cents: number | null) => Promise<void>
  placeholder?: string
  label: string
}) {
  const [text, setText] = useState(moneyInput(value))
  const [focused, setFocused] = useState(false)
  const [state, run] = useSaver()
  useEffect(() => {
    if (!focused) setText(moneyInput(value))
  }, [value, focused])

  const commit = () => {
    setFocused(false)
    const cents = parseMoney(text)
    setText(moneyInput(cents))
    if (cents === value) return
    run(() => onSave(cents))
  }

  return (
    <span className={`cell-money ${state}`}>
      {(focused || text) && <span className="cell-prefix">R$</span>}
      <input
        className="cell-input num"
        aria-label={label}
        inputMode="decimal"
        value={focused ? text : value == null ? '' : fmt(value)}
        placeholder={placeholder}
        onFocus={(e) => {
          setFocused(true)
          setText(moneyInput(value))
          const el = e.currentTarget
          requestAnimationFrame(() => el.select())
        }}
        onChange={(e) => setText(e.target.value)}
        onBlur={commit}
        onKeyDown={keys(() => setText(moneyInput(value)))}
      />
    </span>
  )
}

const brl = new Intl.NumberFormat('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const fmt = (cents: number) => brl.format(cents / 100)

export function InlineDate({
  value,
  onSave,
  label,
  refYm,
}: {
  value: string | null
  onSave: (iso: string | null) => Promise<void>
  label: string
  refYm: string
}) {
  const [state, run] = useSaver()
  return (
    <DateInput
      className={`cell cell-date ${value ? '' : 'blank'} ${state}`}
      label={label}
      value={value}
      refYm={refYm}
      placeholder="dd/mm"
      onCommit={(v) => run(() => onSave(v))}
    />
  )
}

export function InlineSelect({
  value,
  options,
  onSave,
  label,
}: {
  value: number | null
  options: { value: number; label: string; color?: string }[]
  onSave: (v: number | null) => Promise<void>
  label: string
}) {
  const [state, run] = useSaver()
  // Com cor (contas), a célula vira uma etiqueta colorida igual em todas as linhas.
  const color = options.find((o) => o.value === value)?.color
  const fg = color ? textOn(color) : undefined
  return (
    <select
      className={`cell-input cell-select ${value == null ? 'blank' : ''} ${color ? `colored ${fg === '#ffffff' ? 'on-dark' : 'on-light'}` : ''} ${state}`}
      style={color ? { backgroundColor: color, color: fg } : undefined}
      aria-label={label}
      value={value ?? ''}
      onChange={(e) => {
        const next = e.target.value ? Number(e.target.value) : null
        if (next !== value) run(() => onSave(next))
      }}
    >
      <option value="" style={{ backgroundColor: '#fff', color: '#13201c' }}>
        —
      </option>
      {options.map((o) => (
        <option
          key={o.value}
          value={o.value}
          style={o.color ? { backgroundColor: o.color, color: textOn(o.color) } : undefined}
        >
          {o.label}
        </option>
      ))}
    </select>
  )
}
