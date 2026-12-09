// Cadastros (contas, categorias, recorrentes) carregados uma vez e compartilhados entre as telas.
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api, type Account, type Card, type Category, type Recurring } from './api'

interface CatalogValue {
  accounts: Account[]
  categories: Category[]
  recurring: Recurring[]
  cards: Card[]
  loading: boolean
  reload: () => Promise<void>
  accountName: (id: number | null) => string
  category: (id: number | null) => Category | undefined
}

const Ctx = createContext<CatalogValue | null>(null)

export function CatalogProvider({ children }: { children: ReactNode }) {
  const [accounts, setAccounts] = useState<Account[]>([])
  const [categories, setCategories] = useState<Category[]>([])
  const [recurring, setRecurring] = useState<Recurring[]>([])
  const [cards, setCards] = useState<Card[]>([])
  const [loading, setLoading] = useState(true)

  const reload = useCallback(async () => {
    const [a, c, r, k] = await Promise.all([
      api.accounts.list(),
      api.categories.list(),
      api.recurring.list(),
      api.cards.list(),
    ])
    setAccounts(a)
    setCategories(c)
    setRecurring(r)
    setCards(k)
    setLoading(false)
  }, [])

  useEffect(() => {
    reload().catch(() => setLoading(false))
  }, [reload])

  const value = useMemo<CatalogValue>(() => {
    const accById = new Map(accounts.map((a) => [a.id, a]))
    const catById = new Map(categories.map((c) => [c.id, c]))
    return {
      accounts,
      categories,
      recurring,
      cards,
      loading,
      reload,
      accountName: (id) => (id == null ? '—' : (accById.get(id)?.name ?? '—')),
      category: (id) => (id == null ? undefined : catById.get(id)),
    }
  }, [accounts, categories, recurring, cards, loading, reload])

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useCatalog(): CatalogValue {
  const v = useContext(Ctx)
  if (!v) throw new Error('useCatalog fora do CatalogProvider')
  return v
}
