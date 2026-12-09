// Formatação de dinheiro, datas e meses (pt-BR).

const brl = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' })

export const money = (cents: number | null | undefined) => (cents == null ? '—' : brl.format(cents / 100))

/** Converte o que foi digitado ("1.234,56", "1234.5", "R$ 80") em centavos. null se vazio/ inválido. */
export function parseMoney(text: string): number | null {
  let t = text.replace(/[R$\s]/g, '')
  if (!t) return null
  if (t.includes(',')) t = t.replace(/\./g, '').replace(',', '.')
  const n = Number(t)
  return Number.isFinite(n) && n >= 0 ? Math.round(n * 100) : null
}

/** Centavos -> texto editável ("1234,56"). */
export const moneyInput = (cents: number | null | undefined) =>
  cents == null ? '' : (cents / 100).toFixed(2).replace('.', ',')

export const shortDate = (iso: string | null) => (iso ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}` : '—')

export function todayIso(): string {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

export const currentYm = () => todayIso().slice(0, 7)

export function shiftYm(ym: string, delta: number): string {
  const [y, m] = ym.split('-').map(Number)
  const idx = y * 12 + (m - 1) + delta
  return `${Math.floor(idx / 12)}-${String((idx % 12) + 1).padStart(2, '0')}`
}

const MONTHS = ['Janeiro', 'Fevereiro', 'Março', 'Abril', 'Maio', 'Junho', 'Julho', 'Agosto', 'Setembro', 'Outubro', 'Novembro', 'Dezembro']
export function monthLabel(ym: string): string {
  const [y, m] = ym.split('-').map(Number)
  return `${MONTHS[m - 1]} ${y}`
}

export type Status = 'paid' | 'overdue' | 'pending'
export function entryStatus(e: { payment_date: string | null; due_date: string | null }): Status {
  if (e.payment_date) return 'paid'
  if (e.due_date && e.due_date < todayIso()) return 'overdue'
  return 'pending'
}
