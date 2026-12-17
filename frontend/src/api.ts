// Cliente da API. Mesma origem do front (proxy do Vite / Nginx), sessão via cookie.

export type Kind = 'expense' | 'income'
export type AccountKind = 'corrente' | 'poupanca' | 'investimento' | 'dinheiro' | 'outro'

export interface User { id: number; email: string; name: string; picture: string }
export interface Account { id: number; name: string; bank: string; kind: AccountKind; color: string; active: boolean }
/** Categoria dos gastos: compras do cartão e despesas do controle mensal. */
export interface Category { id: number; name: string; color: string; active: boolean }
export interface Card {
  id: number
  name: string
  bank: string
  color: string
  due_day: number | null
  account_id: number | null
  active: boolean
}
export interface CardTx {
  id: number
  date: string
  description: string
  /** Positivo = gasto; negativo = estorno. */
  amount_cents: number
  installment: string
  category_id: number | null
  reimbursable: boolean
  notes: string
  /** Categoria que a classificação automática sugeriu na importação. */
  suggested_category_id: number | null
  /** Confiança da sugestão, de 0 a 1. */
  confidence: number | null
  /** Conferida por vocês (corrigida ou confirmada). */
  reviewed: boolean
}
export type CardTxIn = Omit<CardTx, 'id' | 'notes' | 'suggested_category_id' | 'reviewed'>
export interface InvoiceSummary {
  total_cents: number
  own_cents: number
  reimbursable_cents: number
  uncategorized_count: number
  by_category: { category_id: number | null; cents: number }[]
  to_review_count: number
  suggested_count: number
  checked_count: number
  hits_count: number
  model_checked_count: number
  model_hits_count: number
}
export interface Invoice {
  id: number
  card_id: number
  ym: string
  file_name: string
  entry_id: number | null
  transactions: CardTx[]
  summary: InvoiceSummary
}
export interface InvoiceBrief { id: number; card_id: number; ym: string; total_cents: number; uncategorized_count: number; to_review_count: number }
export interface ImportPreview {
  card_id: number
  format: string
  ym: string
  exists: boolean
  rows: CardTxIn[]
  total_cents: number
}
export interface Recurring {
  id: number
  name: string
  kind: Kind
  default_amount_cents: number
  due_day: number | null
  account_id: number | null
  /** Só em despesas; vale para o item em todos os meses. */
  category_id: number | null
  active: boolean
  notes: string
}
export interface Entry {
  id: number
  ym: string
  recurring_item_id: number | null
  name: string
  kind: Kind
  due_date: string | null
  payment_date: string | null
  expected_cents: number
  actual_cents: number | null
  account_id: number | null
  category_id: number | null
  /** Fatura de cartão que gerou a despesa: a categoria é a de cada compra. */
  invoice_id: number | null
  notes: string
}
export type EntryInput = Omit<Entry, 'id' | 'ym' | 'recurring_item_id' | 'invoice_id'>
export interface KindSummary {
  expected_cents: number
  actual_cents: number
  paid_count: number
  pending_count: number
  overdue_count: number
}
export interface CategoryTotal {
  category_id: number | null
  cents: number
  /** Despesas do controle mensal. */
  monthly_cents: number
  /** Compras do cartão, sem as reembolsáveis. */
  card_cents: number
}
export interface MonthData {
  ym: string
  generated: boolean
  entries: Entry[]
  summary: {
    income: KindSummary
    expense: KindSummary
    balance_expected_cents: number
    balance_actual_cents: number
  }
  by_category: CategoryTotal[]
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message)
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(`/api${path}`, {
    method,
    credentials: 'same-origin',
    headers: body !== undefined ? { 'Content-Type': 'application/json' } : undefined,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })
  if (res.status === 401 && path !== '/auth/me') {
    window.dispatchEvent(new Event('sf:unauthorized'))
  }
  if (!res.ok) {
    let msg = `Erro ${res.status}`
    try {
      const data = await res.json()
      if (typeof data.detail === 'string') msg = data.detail
      else if (Array.isArray(data.detail)) msg = data.detail.map((d: { msg: string }) => d.msg).join('; ')
    } catch {
      /* resposta sem JSON */
    }
    throw new ApiError(res.status, msg)
  }
  return (res.status === 204 ? undefined : await res.json()) as T
}

const get = <T,>(p: string) => request<T>('GET', p)
const post = <T,>(p: string, b?: unknown) => request<T>('POST', p, b ?? {})
const put = <T,>(p: string, b: unknown) => request<T>('PUT', p, b)
const patch = <T,>(p: string, b: unknown) => request<T>('PATCH', p, b)
const del = (p: string) => request<void>('DELETE', p)

function crud<T, In>(base: string) {
  return {
    list: () => get<T[]>(base),
    create: (b: In) => post<T>(base, b),
    update: (id: number, b: In) => put<T>(`${base}/${id}`, b),
    remove: (id: number) => del(`${base}/${id}`),
  }
}

export const api = {
  auth: {
    me: () => get<User>('/auth/me'),
    config: () => get<{ dev_login: boolean; google: boolean }>('/auth/config'),
    devLogin: (email: string) => post<User>('/auth/dev-login', { email }),
    logout: () => post<void>('/auth/logout'),
  },
  accounts: crud<Account, Omit<Account, 'id'>>('/accounts'),
  categories: crud<Category, Omit<Category, 'id'>>('/categories'),
  recurring: crud<Recurring, Omit<Recurring, 'id'>>('/recurring'),
  cards: crud<Card, Omit<Card, 'id'>>('/cards'),
  invoices: {
    list: (ym: string) => get<InvoiceBrief[]>(`/invoices?ym=${ym}`),
    get: (id: number) => get<Invoice>(`/invoices/${id}`),
    preview: (card_id: number, file_name: string, content_b64: string) =>
      post<ImportPreview>('/invoices/preview', { card_id, file_name, content_b64 }),
    import: (card_id: number, ym: string, file_name: string, rows: CardTxIn[]) =>
      post<Invoice>('/invoices', { card_id, ym, file_name, rows }),
    remove: (id: number) => del(`/invoices/${id}`),
    updateTx: (id: number, b: { category_id?: number | null; reimbursable?: boolean; notes?: string; reviewed?: boolean }) =>
      patch<Invoice>(`/card-transactions/${id}`, b),
    reviewAll: (id: number) => post<Invoice>(`/invoices/${id}/review-all`, {}),
  },
  months: {
    get: (ym: string) => get<MonthData>(`/months/${ym}`),
    syncRecurring: (ym: string) => post<MonthData>(`/months/${ym}/sync-recurring`),
    createEntry: (ym: string, b: EntryInput) => post<Entry>(`/months/${ym}/entries`, b),
  },
  entries: {
    update: (id: number, b: Partial<EntryInput>) => patch<Entry>(`/entries/${id}`, b),
    remove: (id: number) => del(`/entries/${id}`),
  },
}
