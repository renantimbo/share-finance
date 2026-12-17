// Janela para criar um lançamento avulso no mês (a edição é feita direto na tabela).
import { useState, type FormEvent } from 'react'
import type { EntryInput, Kind } from '../api'
import { useCatalog } from '../catalog'
import { todayIso } from '../format'
import { DateInput } from './DateInput'
import { Field, Modal, MoneyField } from './ui'

// O valor previsto é opcional: vazio é salvo como 0, que a tabela mostra como "—".
type Form = Omit<EntryInput, 'expected_cents'> & { expected_cents: number | null }

const blank = (kind: Kind): Form => ({
  name: '',
  kind,
  due_date: null,
  payment_date: null,
  expected_cents: null,
  actual_cents: null,
  account_id: null,
  category_id: null,
  notes: '',
})

export default function EntryForm({
  kind,
  ym,
  onSave,
  onClose,
}: {
  kind: Kind
  /** Mês do lançamento: referência do calendário e das datas digitadas sem mês. */
  ym: string
  onSave: (data: EntryInput) => Promise<void>
  onClose: () => void
}) {
  const { accounts, categories } = useCatalog()
  const [form, setForm] = useState<Form>(() => blank(kind))
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const set = <K extends keyof Form>(k: K, v: Form[K]) => setForm((f) => ({ ...f, [k]: v }))

  const isIncome = form.kind === 'income'
  const accs = accounts.filter((a) => a.active)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setSaving(true)
    setError('')
    try {
      // Receita não tem vencimento, conta nem categoria: não envia o que ficou de uma troca de tipo.
      await onSave({
        ...form,
        expected_cents: form.expected_cents ?? 0,
        ...(isIncome ? { due_date: null, account_id: null, category_id: null } : {}),
      })
      onClose()
    } catch (err) {
      setError((err as Error).message)
      setSaving(false)
    }
  }

  return (
    <Modal title={isIncome ? 'Nova receita' : 'Nova despesa'} onClose={onClose}>
      <form className="form" onSubmit={submit}>
        <div className="segmented">
          {(['expense', 'income'] as const).map((k) => (
            <button type="button" key={k} className={form.kind === k ? 'on' : ''} onClick={() => set('kind', k)}>
              {k === 'expense' ? 'Despesa' : 'Receita'}
            </button>
          ))}
        </div>

        {isIncome ? (
          <Field label="Descrição">
            <input value={form.name} onChange={(e) => set('name', e.target.value)} required autoFocus maxLength={150} />
          </Field>
        ) : (
          <div className="grid-2">
            <Field label="Descrição">
              <input value={form.name} onChange={(e) => set('name', e.target.value)} required autoFocus maxLength={150} />
            </Field>
            <Field label="Vencimento (opcional)">
              <DateInput label="Vencimento" refYm={ym} value={form.due_date} onCommit={(v) => set('due_date', v)} />
            </Field>
          </div>
        )}

        <div className="grid-2">
          <Field label="Valor previsto (opcional)">
            <MoneyField value={form.expected_cents} onChange={(v) => set('expected_cents', v)} />
          </Field>
          <Field label="Valor real">
            <div className="row-input">
              <MoneyField value={form.actual_cents} onChange={(v) => set('actual_cents', v)} placeholder="—" />
              <button
                type="button"
                className="btn small ghost"
                disabled={form.expected_cents == null}
                onClick={() => set('actual_cents', form.expected_cents)}
              >
                = previsto
              </button>
            </div>
          </Field>
        </div>

        <div className="grid-2">
          <Field label={isIncome ? 'Data de recebimento' : 'Data de pagamento'}>
            <div className="row-input">
              <DateInput
                label={isIncome ? 'Data de recebimento' : 'Data de pagamento'}
                refYm={ym}
                value={form.payment_date}
                onCommit={(v) => set('payment_date', v)}
              />
              <button type="button" className="btn small ghost" onClick={() => set('payment_date', todayIso())}>
                hoje
              </button>
            </div>
          </Field>
          {!isIncome && (
            <Field label="Conta que pagou">
              <select
                value={form.account_id ?? ''}
                onChange={(e) => set('account_id', e.target.value ? Number(e.target.value) : null)}
              >
                <option value="">—</option>
                {accs.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name}
                  </option>
                ))}
              </select>
            </Field>
          )}
        </div>

        {!isIncome && (
          <Field label="Categoria (opcional)">
            <select
              value={form.category_id ?? ''}
              onChange={(e) => set('category_id', e.target.value ? Number(e.target.value) : null)}
            >
              <option value="">—</option>
              {categories.filter((c) => c.active).map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </Field>
        )}

        <Field label="Observações">
          <textarea rows={2} value={form.notes} onChange={(e) => set('notes', e.target.value)} />
        </Field>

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
