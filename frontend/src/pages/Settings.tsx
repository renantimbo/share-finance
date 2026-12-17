import { useState, type FormEvent, type ReactNode } from 'react'
import { Pencil, Plus, Trash2 } from 'lucide-react'
import { api, type Account, type AccountKind, type Card, type Category, type Kind, type Recurring } from '../api'
import { useCatalog } from '../catalog'
import { DayPicker, Empty, Field, Modal, MoneyField } from '../components/ui'
import { ACCOUNT_COLORS, nextAccountColor, textOn } from '../colors'
import { money } from '../format'

const ACCOUNT_KINDS: Record<AccountKind, string> = {
  corrente: 'Conta corrente',
  poupanca: 'Poupança',
  investimento: 'Investimento',
  dinheiro: 'Dinheiro',
  outro: 'Outro',
}
const KIND_LABEL: Record<Kind, string> = { expense: 'Despesa', income: 'Receita' }

type Dialog =
  | { type: 'recurring'; item?: Recurring }
  | { type: 'account'; item?: Account }
  | { type: 'category'; item?: Category }
  | { type: 'card'; item?: Card }
  | null

export default function SettingsPage() {
  const { accounts, categories, recurring, cards, reload, accountName, category } = useCatalog()
  const [dialog, setDialog] = useState<Dialog>(null)

  const remove = async (label: string, fn: () => Promise<void>) => {
    if (!confirm(`Excluir "${label}"?`)) return
    try {
      await fn()
      await reload()
    } catch (err) {
      alert((err as Error).message)
    }
  }

  return (
    <div className="page">
      <div className="page-head">
        <h1>Cadastros</h1>
      </div>

      <Section
        title="Itens recorrentes"
        hint="Entram sozinhos em cada mês novo. Ex.: aluguel, água, luz, internet, salário."
        onAdd={() => setDialog({ type: 'recurring' })}
      >
        {recurring.length === 0 ? (
          <Empty>Nenhum recorrente ainda.</Empty>
        ) : (
          <ul className="list">
            {recurring.map((r) => {
              return (
                <li key={r.id} className={r.active ? '' : 'inactive'}>
                  <div>
                    <strong>{r.name}</strong>
                    <span className="muted small">
                      {KIND_LABEL[r.kind]}
                      {r.due_day ? ` · vence dia ${r.due_day}` : ''}
                      {r.category_id != null && ` · ${category(r.category_id)?.name ?? ''}`}
                      {!r.active && ' · inativo'}
                    </span>
                  </div>
                  <span className={`num ${r.kind === 'income' ? 'pos' : ''}`}>{money(r.default_amount_cents || null)}</span>
                  <RowActions
                    onEdit={() => setDialog({ type: 'recurring', item: r })}
                    onDelete={() => remove(r.name, () => api.recurring.remove(r.id))}
                  />
                </li>
              )
            })}
          </ul>
        )}
      </Section>

      <Section title="Contas bancárias" onAdd={() => setDialog({ type: 'account' })}>
        {accounts.length === 0 ? (
          <Empty>Cadastre as contas de onde saem os pagamentos (Nubank, C6…).</Empty>
        ) : (
          <ul className="list">
            {accounts.map((a) => (
              <li key={a.id} className={a.active ? '' : 'inactive'}>
                <div>
                  <AccountChip name={a.name} color={a.color} />
                  <span className="muted small">
                    {[a.bank, ACCOUNT_KINDS[a.kind], !a.active && 'inativa'].filter(Boolean).join(' · ')}
                  </span>
                </div>
                <RowActions
                  onEdit={() => setDialog({ type: 'account', item: a })}
                  onDelete={() => remove(a.name, () => api.accounts.remove(a.id))}
                />
              </li>
            ))}
          </ul>
        )}
      </Section>

      <Section
        title="Cartões de crédito"
        hint="A fatura importada na aba Cartões vira a despesa “Fatura <cartão>” no mês do vencimento."
        onAdd={() => setDialog({ type: 'card' })}
      >
        {cards.length === 0 ? (
          <Empty>Cadastre os cartões (Nubank, C6…) para importar as faturas.</Empty>
        ) : (
          <ul className="list">
            {cards.map((c) => (
              <li key={c.id} className={c.active ? '' : 'inactive'}>
                <div>
                  <AccountChip name={c.name} color={c.color} />
                  <span className="muted small">
                    {[
                      c.bank,
                      c.due_day ? `vence dia ${c.due_day}` : null,
                      c.account_id ? `pago pela ${accountName(c.account_id)}` : null,
                      !c.active && 'inativo',
                    ]
                      .filter(Boolean)
                      .join(' · ')}
                  </span>
                </div>
                <RowActions
                  onEdit={() => setDialog({ type: 'card', item: c })}
                  onDelete={() => remove(c.name, () => api.cards.remove(c.id))}
                />
              </li>
            ))}
          </ul>
        )}
      </Section>

      <Section
        title="Categorias"
        hint="Classificam as despesas do Mensal e as compras do cartão (Comida, Lazer, Estudo…) e montam os dashboards."
        onAdd={() => setDialog({ type: 'category' })}>
        <ul className="list chips">
          {categories.map((c) => (
            <li key={c.id} className={c.active ? '' : 'inactive'}>
              <div className="chip-name">
                <i style={{ background: c.color }} />
                <strong>{c.name}</strong>
              </div>
              <RowActions
                onEdit={() => setDialog({ type: 'category', item: c })}
                onDelete={() => remove(c.name, () => api.categories.remove(c.id))}
              />
            </li>
          ))}
        </ul>
      </Section>

      {dialog?.type === 'recurring' && <RecurringDialog item={dialog.item} onClose={() => setDialog(null)} />}
      {dialog?.type === 'account' && <AccountDialog item={dialog.item} onClose={() => setDialog(null)} />}
      {dialog?.type === 'category' && <CategoryDialog item={dialog.item} onClose={() => setDialog(null)} />}
      {dialog?.type === 'card' && <CardDialog item={dialog.item} onClose={() => setDialog(null)} />}
    </div>
  )
}

function Section({ title, hint, onAdd, children }: { title: string; hint?: string; onAdd: () => void; children: ReactNode }) {
  return (
    <section className="block">
      <div className="block-head">
        <div>
          <h2>{title}</h2>
          {hint && <p className="muted small">{hint}</p>}
        </div>
        <button className="btn" onClick={onAdd}>
          <Plus size={16} /> Novo
        </button>
      </div>
      {children}
    </section>
  )
}

function RowActions({ onEdit, onDelete }: { onEdit: () => void; onDelete: () => void }) {
  return (
    <span className="actions">
      <button className="icon-btn" title="Editar" onClick={onEdit}>
        <Pencil size={16} />
      </button>
      <button className="icon-btn danger" title="Excluir" onClick={onDelete}>
        <Trash2 size={16} />
      </button>
    </span>
  )
}

/** Formulário genérico em modal: cuida de salvar, erro e recarregar os cadastros. */
function FormDialog<T>({
  title,
  initial,
  save,
  onClose,
  children,
}: {
  title: string
  initial: T
  save: (v: T) => Promise<unknown>
  onClose: () => void
  children: (v: T, set: <K extends keyof T>(k: K, val: T[K]) => void) => ReactNode
}) {
  const { reload } = useCatalog()
  const [value, setValue] = useState<T>(initial)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const set = <K extends keyof T>(k: K, val: T[K]) => setValue((v) => ({ ...v, [k]: val }))

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setSaving(true)
    try {
      await save(value)
      await reload()
      onClose()
    } catch (err) {
      setError((err as Error).message)
      setSaving(false)
    }
  }

  return (
    <Modal title={title} onClose={onClose}>
      <form className="form" onSubmit={submit}>
        {children(value, set)}
        {error && <p className="alert">{error}</p>}
        <div className="form-actions">
          <button type="button" className="btn ghost" onClick={onClose}>
            Cancelar
          </button>
          <button type="submit" className="btn primary" disabled={saving}>
            {saving ? 'Salvando…' : 'Salvar'}
          </button>
        </div>
      </form>
    </Modal>
  )
}

function ActiveToggle({ value, onChange, label }: { value: boolean; onChange: (v: boolean) => void; label: string }) {
  return (
    <label className="check">
      <input type="checkbox" checked={value} onChange={(e) => onChange(e.target.checked)} />
      {label}
    </label>
  )
}

// O valor padrão é opcional: vazio no formulário é salvo como 0, e 0 aparece como vazio.
type RecurringForm = Omit<Recurring, 'id' | 'default_amount_cents'> & { default_amount_cents: number | null }

function RecurringDialog({ item, onClose }: { item?: Recurring; onClose: () => void }) {
  const { categories } = useCatalog()
  const initial: RecurringForm = item ? { ...item, default_amount_cents: item.default_amount_cents || null } : {
    name: '',
    kind: 'expense',
    default_amount_cents: null,
    due_day: null,
    account_id: null,
    category_id: null,
    active: true,
    notes: '',
  }
  return (
    <FormDialog
      title={item ? 'Editar recorrente' : 'Novo recorrente'}
      initial={initial}
      onClose={onClose}
      save={(v) => {
        const data = { ...v, default_amount_cents: v.default_amount_cents ?? 0 }
        return item ? api.recurring.update(item.id, data) : api.recurring.create(data)
      }}
    >
      {(v, set) => (
        <>
          <div className="segmented">
            {(['expense', 'income'] as const).map((k) => (
              <button
                type="button"
                key={k}
                className={v.kind === k ? 'on' : ''}
                onClick={() => set('kind', k)}
              >
                {KIND_LABEL[k]}
              </button>
            ))}
          </div>
          <Field label="Nome">
            <input value={v.name} onChange={(e) => set('name', e.target.value)} required autoFocus maxLength={150} />
          </Field>
          <div className="grid-2">
            <Field label="Valor padrão (opcional)">
              <MoneyField value={v.default_amount_cents} onChange={(c) => set('default_amount_cents', c)} />
            </Field>
            <Field label="Dia do vencimento (opcional)">
              <DayPicker value={v.due_day} onChange={(d) => set('due_day', d)} />
            </Field>
          </div>
          {v.kind === 'expense' && (
            <Field label="Categoria (opcional)">
              <select
                value={v.category_id ?? ''}
                onChange={(e) => set('category_id', e.target.value ? Number(e.target.value) : null)}
              >
                <option value="">—</option>
                {categories.filter((c) => c.active || c.id === v.category_id).map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </Field>
          )}
          <Field label="Observações">
            <textarea rows={2} value={v.notes} onChange={(e) => set('notes', e.target.value)} />
          </Field>
          <ActiveToggle value={v.active} onChange={(a) => set('active', a)} label="Ativo (entra nos próximos meses)" />
          <p className="form-note">
            {item
              ? 'Ao salvar, as mudanças valem do mês atual em diante, só nas contas ainda não pagas. Meses passados e contas pagas não mudam. A exceção é a categoria, que vale para o item em todos os meses.'
              : 'Entra já no mês atual e nos próximos.'}
          </p>
        </>
      )}
    </FormDialog>
  )
}

/** Paleta de cores com marcação das já usadas por outros itens, mais uma cor livre. */
function ColorPicker({
  value,
  onChange,
  used,
}: {
  value: string
  onChange: (c: string) => void
  used: { name: string; color: string }[]
}) {
  return (
    <div className="swatches">
      {ACCOUNT_COLORS.map((c) => {
        const usedBy = used.find((u) => u.color.toUpperCase() === c)
        return (
          <button
            type="button"
            key={c}
            className={`swatch${value.toUpperCase() === c ? ' on' : ''}`}
            style={{ backgroundColor: c }}
            title={usedBy ? `Já usada por ${usedBy.name}` : c}
            onClick={() => onChange(c)}
          >
            {usedBy && <span className="swatch-used" />}
          </button>
        )
      })}
      <label className={`swatch custom${ACCOUNT_COLORS.includes(value.toUpperCase()) ? '' : ' on'}`} title="Outra cor">
        <input type="color" value={value} onChange={(e) => onChange(e.target.value.toUpperCase())} />
      </label>
    </div>
  )
}

function AccountChip({ name, color }: { name: string; color: string }) {
  return (
    <span className="account-chip" style={{ backgroundColor: color, color: textOn(color) }}>
      {name || 'Nome da conta'}
    </span>
  )
}

function AccountDialog({ item, onClose }: { item?: Account; onClose: () => void }) {
  const { accounts } = useCatalog()
  const initial: Omit<Account, 'id'> = item ?? {
    name: '',
    bank: '',
    kind: 'corrente',
    color: nextAccountColor(accounts.map((a) => a.color)),
    active: true,
  }
  return (
    <FormDialog
      title={item ? 'Editar conta' : 'Nova conta'}
      initial={initial}
      onClose={onClose}
      save={(v) => (item ? api.accounts.update(item.id, v) : api.accounts.create(v))}
    >
      {(v, set) => (
        <>
          <Field label="Nome" hint='Ex.: "Nubank Renan", "C6 conjunta"'>
            <input value={v.name} onChange={(e) => set('name', e.target.value)} required autoFocus maxLength={100} />
          </Field>
          <div className="grid-2">
            <Field label="Banco">
              <input value={v.bank} onChange={(e) => set('bank', e.target.value)} maxLength={100} />
            </Field>
            <Field label="Tipo">
              <select value={v.kind} onChange={(e) => set('kind', e.target.value as AccountKind)}>
                {Object.entries(ACCOUNT_KINDS).map(([k, label]) => (
                  <option key={k} value={k}>
                    {label}
                  </option>
                ))}
              </select>
            </Field>
          </div>
          <Field label="Cor" hint="Aparece na tabela do mês sempre que esta conta for escolhida.">
            <ColorPicker
              value={v.color}
              onChange={(c) => set('color', c)}
              used={accounts.filter((a) => a.id !== item?.id)}
            />
          </Field>
          <div className="chip-preview">
            <span className="muted small">Na tabela:</span>
            <AccountChip name={v.name} color={v.color} />
          </div>
          <ActiveToggle value={v.active} onChange={(a) => set('active', a)} label="Ativa" />
        </>
      )}
    </FormDialog>
  )
}

function CategoryDialog({ item, onClose }: { item?: Category; onClose: () => void }) {
  const initial: Omit<Category, 'id'> = item ?? { name: '', color: '#1D9E75', active: true }
  return (
    <FormDialog
      title={item ? 'Editar categoria' : 'Nova categoria'}
      initial={initial}
      onClose={onClose}
      save={(v) => (item ? api.categories.update(item.id, v) : api.categories.create(v))}
    >
      {(v, set) => (
        <>
          <div className="grid-2">
            <Field label="Nome">
              <input value={v.name} onChange={(e) => set('name', e.target.value)} required autoFocus maxLength={100} />
            </Field>
            <Field label="Cor">
              <input type="color" value={v.color} onChange={(e) => set('color', e.target.value.toUpperCase())} />
            </Field>
          </div>
          <ActiveToggle value={v.active} onChange={(a) => set('active', a)} label="Ativa" />
        </>
      )}
    </FormDialog>
  )
}

function CardDialog({ item, onClose }: { item?: Card; onClose: () => void }) {
  const { cards, accounts } = useCatalog()
  const initial: Omit<Card, 'id'> = item ?? {
    name: '',
    bank: '',
    color: nextAccountColor(cards.map((c) => c.color)),
    due_day: null,
    account_id: null,
    active: true,
  }
  return (
    <FormDialog
      title={item ? 'Editar cartão' : 'Novo cartão'}
      initial={initial}
      onClose={onClose}
      save={(v) => (item ? api.cards.update(item.id, v) : api.cards.create(v))}
    >
      {(v, set) => (
        <>
          <div className="grid-2">
            <Field label="Nome" hint='Ex.: "Nubank Renan", "C6 Ady"'>
              <input value={v.name} onChange={(e) => set('name', e.target.value)} required autoFocus maxLength={100} />
            </Field>
            <Field label="Banco">
              <input value={v.bank} onChange={(e) => set('bank', e.target.value)} maxLength={100} />
            </Field>
          </div>
          <div className="grid-2">
            <Field label="Dia do vencimento da fatura">
              <DayPicker value={v.due_day} onChange={(d) => set('due_day', d)} />
            </Field>
            <Field label="Conta que paga a fatura">
              <select
                value={v.account_id ?? ''}
                onChange={(e) => set('account_id', e.target.value ? Number(e.target.value) : null)}
              >
                <option value="">—</option>
                {accounts
                  .filter((a) => a.active || a.id === v.account_id)
                  .map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.name}
                    </option>
                  ))}
              </select>
            </Field>
          </div>
          <Field label="Cor">
            <ColorPicker value={v.color} onChange={(c) => set('color', c)} used={cards.filter((c) => c.id !== item?.id)} />
          </Field>
          <ActiveToggle value={v.active} onChange={(a) => set('active', a)} label="Ativo" />
        </>
      )}
    </FormDialog>
  )
}
