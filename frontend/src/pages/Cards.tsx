import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  Briefcase,
  Check,
  CheckCheck,
  ChevronLeft,
  ChevronRight,
  CreditCard,
  FileUp,
  Home,
  PieChart,
  Receipt,
  Sparkles,
  Trash2,
  Upload,
} from 'lucide-react'
import { api, type Card, type CardTx, type ImportPreview, type Invoice, type InvoiceBrief } from '../api'
import { useCatalog } from '../catalog'
import { textOn } from '../colors'
import { InlineSelect } from '../components/Inline'
import { Empty, Loading, Modal, StatCard } from '../components/ui'
import { currentYm, money, monthLabel, shiftYm, shortDate } from '../format'

type Filter = 'all' | 'review' | 'uncategorized' | 'reimbursable'

/** Igual ao backend (classifier.REVIEW_BELOW): abaixo disso a sugestão pede conferência. */
const REVIEW_BELOW = 0.75

function needsReview(t: CardTx) {
  if (t.reviewed || t.reimbursable) return false
  return t.category_id == null || t.confidence == null || t.confidence < REVIEW_BELOW
}

function pct(n: number) {
  return `${Math.round(n * 100)}%`
}

function confTone(c: number) {
  return c >= REVIEW_BELOW ? 'high' : c >= 0.5 ? 'mid' : 'low'
}

export default function Cards() {
  const params = useParams()
  const navigate = useNavigate()
  const ym = params.ym && /^\d{4}-\d{2}$/.test(params.ym) ? params.ym : currentYm()
  const { cards, loading: catalogLoading } = useCatalog()
  const activeCards = cards.filter((c) => c.active)
  const [cardId, setCardId] = useState<number | null>(null)
  const [briefs, setBriefs] = useState<InvoiceBrief[] | null>(null)
  const [invoice, setInvoice] = useState<Invoice | null>(null)
  const [importing, setImporting] = useState(false)

  const card = activeCards.find((c) => c.id === cardId) ?? activeCards[0]
  const brief = briefs?.find((b) => b.card_id === card?.id)

  const loadBriefs = useCallback(async () => {
    setBriefs(await api.invoices.list(ym))
  }, [ym])

  useEffect(() => {
    setBriefs(null)
    loadBriefs().catch(() => setBriefs([]))
  }, [loadBriefs])

  useEffect(() => {
    setInvoice(null)
    if (brief) api.invoices.get(brief.id).then(setInvoice).catch(() => undefined)
  }, [brief?.id]) // eslint-disable-line react-hooks/exhaustive-deps

  const go = (delta: number) => navigate(`/cartoes/${shiftYm(ym, delta)}`)

  const onInvoiceChange = (inv: Invoice) => {
    setInvoice(inv)
    setBriefs((bs) =>
      (bs ?? []).map((b) =>
        b.id === inv.id
          ? {
              ...b,
              total_cents: inv.summary.total_cents,
              uncategorized_count: inv.summary.uncategorized_count,
              to_review_count: inv.summary.to_review_count,
            }
          : b,
      ),
    )
  }

  const removeInvoice = async () => {
    if (!invoice || !card) return
    if (!confirm(`Excluir a fatura de ${card.name} de ${monthLabel(ym)}? A despesa no Mensal sai junto, se ainda não foi paga.`))
      return
    await api.invoices.remove(invoice.id)
    setInvoice(null)
    await loadBriefs()
  }

  return (
    <div className="page">
      <div className="page-head">
        <div className="month-nav">
          <button className="icon-btn" onClick={() => go(-1)} title="Mês anterior">
            <ChevronLeft />
          </button>
          <h1>{monthLabel(ym)}</h1>
          <button className="icon-btn" onClick={() => go(1)} title="Próximo mês">
            <ChevronRight />
          </button>
          {ym !== currentYm() && (
            <Link className="btn small glass" to="/cartoes">
              Hoje
            </Link>
          )}
        </div>
        {activeCards.length > 0 && (
          <div className="toolbar">
            <button className="btn primary" onClick={() => setImporting(true)}>
              <Upload size={16} /> Importar fatura
            </button>
          </div>
        )}
      </div>

      {catalogLoading || briefs === null ? (
        <Loading />
      ) : activeCards.length === 0 ? (
        <Empty>
          <p>Nenhum cartão cadastrado.</p>
          <Link className="btn primary" to="/cadastros">
            Cadastrar cartão
          </Link>
        </Empty>
      ) : (
        <>
          <div className="card-tabs" role="tablist">
            {activeCards.map((c) => {
              const b = briefs.find((x) => x.card_id === c.id)
              const on = c.id === card?.id
              return (
                <button
                  key={c.id}
                  role="tab"
                  aria-selected={on}
                  className={`card-tab${on ? ' on' : ''}`}
                  style={{ ['--card' as string]: c.color }}
                  onClick={() => setCardId(c.id)}
                >
                  <span className="card-tab-icon" style={{ backgroundColor: c.color, color: textOn(c.color) }}>
                    <CreditCard size={16} />
                  </span>
                  <span className="card-tab-text">
                    <strong>
                      {c.name}
                      {c.bank && <span className="card-tab-bank">{c.bank}</span>}
                    </strong>
                    <span className="small muted">
                      {b ? money(b.total_cents) : 'sem fatura'}
                      {b && b.to_review_count > 0 && ` · ${b.to_review_count} para conferir`}
                    </span>
                  </span>
                </button>
              )
            })}
          </div>

          {card && !brief && (
            <Empty>
              <p>
                Nenhuma fatura de <strong>{card.name}</strong> em {monthLabel(ym)}.
              </p>
              <button className="btn primary" onClick={() => setImporting(true)}>
                <Upload size={16} /> Importar fatura
              </button>
            </Empty>
          )}
          {card && brief && !invoice && <Loading />}
          {card && invoice && <InvoiceView key={invoice.id} card={card} invoice={invoice} onChange={onInvoiceChange} onDelete={removeInvoice} />}
        </>
      )}

      {importing && (
        <ImportDialog
          cards={activeCards}
          initialCardId={card?.id ?? null}
          onClose={() => setImporting(false)}
          onDone={(inv) => {
            setImporting(false)
            setCardId(inv.card_id)
            if (inv.ym !== ym) navigate(`/cartoes/${inv.ym}`)
            else {
              setInvoice(inv) // reimportação: a fatura mantém o mesmo id
              loadBriefs()
            }
          }}
        />
      )}
    </div>
  )
}

function InvoiceView({
  card,
  invoice,
  onChange,
  onDelete,
}: {
  card: Card
  invoice: Invoice
  onChange: (inv: Invoice) => void
  onDelete: () => void
}) {
  const { categories, category } = useCatalog()
  const [filter, setFilter] = useState<Filter>(invoice.summary.to_review_count > 0 ? 'review' : 'all')
  const s = invoice.summary
  const catOptions = categories
    .filter((c) => c.active || invoice.transactions.some((t) => t.category_id === c.id))
    .map((c) => ({ value: c.id, label: c.name, color: c.color }))

  const rows = invoice.transactions.filter((t) =>
    filter === 'review'
      ? needsReview(t)
      : filter === 'uncategorized'
        ? t.category_id == null && !t.reimbursable
        : filter === 'reimbursable'
          ? t.reimbursable
          : true,
  )
  const unconfirmed = invoice.transactions.filter((t) => !t.reviewed && t.category_id != null).length
  const accuracy = s.checked_count ? s.hits_count / s.checked_count : null
  const modelAccuracy = s.model_checked_count ? s.model_hits_count / s.model_checked_count : null
  const maxCat = Math.max(1, ...s.by_category.map((c) => c.cents))

  const confirmAll = async () => {
    try {
      onChange(await api.invoices.reviewAll(invoice.id))
    } catch (err) {
      alert((err as Error).message)
    }
  }

  const update = async (t: CardTx, data: { category_id?: number | null; reimbursable?: boolean; reviewed?: boolean }) => {
    try {
      onChange(await api.invoices.updateTx(t.id, data))
    } catch (err) {
      alert((err as Error).message)
      throw err
    }
  }

  return (
    <>
      <section className="cards">
        <StatCard label="Total da fatura" icon={Receipt} tone="neg" valueTone="neg" value={money(s.total_cents)} />
        <StatCard
          label="Gasto de vocês"
          icon={Home}
          tone="brand"
          value={money(s.own_cents)}
          sub="sem os reembolsáveis"
        />
        <StatCard
          label="Reembolsável (empresa)"
          icon={Briefcase}
          tone="warn"
          value={money(s.reimbursable_cents)}
          sub={`${invoice.transactions.filter((t) => t.reimbursable).length} compra(s)`}
        />
        <StatCard
          label="Acerto da IA nesta fatura"
          icon={Sparkles}
          tone={s.to_review_count ? 'warn' : 'pos'}
          value={accuracy == null ? '—' : pct(accuracy)}
          progress={accuracy ?? undefined}
          sub={
            <>
              {s.to_review_count ? `${s.to_review_count} para conferir` : 'tudo conferido'}
              {s.checked_count > 0 && ` · ${s.hits_count} de ${s.checked_count} certas`}
              {modelAccuracy != null && s.model_checked_count > s.checked_count && ` · geral ${pct(modelAccuracy)}`}
            </>
          }
        />
      </section>

      {s.by_category.length > 0 && (
        <section className="block">
          <div className="block-head">
            <div className="block-title">
              <span className="block-icon tone-brand">
                <PieChart size={18} />
              </span>
              <div>
                <h2>Gastos de vocês por categoria</h2>
                <p className="muted small">Não inclui as compras marcadas como reembolsáveis.</p>
              </div>
            </div>
          </div>
          <ul className="bars">
            {s.by_category.map((c) => {
              const cat = category(c.category_id)
              return (
                <li key={c.category_id ?? 'none'} className="bars-cat">
                  <span className="bar-label">
                    <i className="dot" style={{ background: cat?.color ?? '#c3ccc9' }} />
                    {cat?.name ?? 'Sem categoria'}
                  </span>
                  <span className="bar-track">
                    <span
                      className="bar-fill"
                      style={{ width: `${Math.max(0, (c.cents / maxCat) * 100)}%`, background: cat?.color ?? '#c3ccc9' }}
                    />
                  </span>
                  <span className="num">{money(c.cents)}</span>
                </li>
              )
            })}
          </ul>
        </section>
      )}

      <section className="block">
        <div className="block-head">
          <div className="block-title">
            <span className="block-icon" style={{ background: card.color, color: textOn(card.color) }}>
              <CreditCard size={18} />
            </span>
            <div>
              <h2>
                Compras · {card.name}
                {card.bank && <span className="muted"> ({card.bank})</span>}
              </h2>
              <p className="muted small">
                {invoice.transactions.length} compra(s) · a IA sugere a categoria; corrigir ensina o modelo e vale para as
                outras compras da mesma loja
              </p>
            </div>
          </div>
          <div className="block-tools">
            <div className="segmented">
              {(
                [
                  ['review', `Conferir (${s.to_review_count})`],
                  ['all', 'Todas'],
                  ['uncategorized', `Sem categoria (${s.uncategorized_count})`],
                  ['reimbursable', 'Reembolsáveis'],
                ] as const
              ).map(([k, label]) => (
                <button key={k} className={filter === k ? 'on' : ''} onClick={() => setFilter(k)}>
                  {label}
                </button>
              ))}
            </div>
            {unconfirmed > 0 && (
              <button
                className="btn small"
                onClick={confirmAll}
                title="Marca como conferidas todas as compras que têm categoria (as que vocês não corrigiram contam como acerto da IA)"
              >
                <CheckCheck size={15} /> Confirmar todas
              </button>
            )}
          </div>
        </div>

        {rows.length === 0 ? (
          <p className="muted">{filter === 'review' ? 'Tudo conferido. Nada para revisar nesta fatura.' : 'Nenhuma compra neste filtro.'}</p>
        ) : (
          <div className="table editable tx-table">
            <div className="tr th">
              <span>Data</span>
              <span>Descrição</span>
              <span>Categoria</span>
              <span>IA</span>
              <span>Reembolso</span>
              <span className="num">Valor</span>
            </div>
            {rows.map((t) => (
              <div
                className={`tr${t.reimbursable ? ' status-reimb' : needsReview(t) ? ' status-review' : t.category_id == null ? ' status-pending' : ' status-paid'}`}
                key={t.id}
              >
                <span data-label="Data">{shortDate(t.date)}</span>
                <span className="desc">
                  <strong title={t.description}>{t.description}</strong>
                  {t.installment && <span className="note">parcela {t.installment}</span>}
                </span>
                <span data-label="Categoria">
                  <InlineSelect
                    label="Categoria"
                    value={t.category_id}
                    options={catOptions}
                    onSave={(category_id) => update(t, { category_id })}
                  />
                </span>
                <span data-label="IA">
                  <AiBadge t={t} onConfirm={() => update(t, { reviewed: true }).catch(() => undefined)} />
                </span>
                <span data-label="Reembolso">
                  <button
                    className={`reimb-toggle${t.reimbursable ? ' on' : ''}`}
                    title={t.reimbursable ? 'Reembolsável pela empresa (clique para desmarcar)' : 'Marcar como reembolsável pela empresa'}
                    onClick={() => update(t, { reimbursable: !t.reimbursable }).catch(() => undefined)}
                  >
                    <Briefcase size={14} /> {t.reimbursable ? 'Empresa' : 'Nosso'}
                  </button>
                </span>
                <span data-label="Valor" className={`num tx-amount${t.amount_cents < 0 ? ' pos' : ''}`}>
                  {money(t.amount_cents)}
                </span>
              </div>
            ))}
          </div>
        )}
        <div className="invoice-foot">
          <span className="muted small">
            {invoice.file_name && `Arquivo: ${invoice.file_name} · `}A fatura está no Mensal como “Fatura {card.name}”.
          </span>
          <button className="btn small ghost danger-text" onClick={onDelete}>
            <Trash2 size={14} /> Excluir fatura
          </button>
        </div>
      </section>
    </>
  )
}

/** Confiança da sugestão + botão de confirmar (ou o sinal de conferida). */
function AiBadge({ t, onConfirm }: { t: CardTx; onConfirm: () => void }) {
  const { category } = useCatalog()
  if (t.reviewed) {
    const fixed = t.suggested_category_id != null && t.suggested_category_id !== t.category_id
    const sug = category(t.suggested_category_id)
    return (
      <span
        className={`ai-done${fixed ? ' fixed' : ''}`}
        title={fixed ? `Corrigida por vocês (a IA tinha sugerido ${sug?.name ?? 'outra'})` : 'Conferida'}
      >
        <Check size={13} /> {fixed ? 'corrigida' : 'ok'}
      </span>
    )
  }
  if (t.confidence == null || t.category_id == null)
    return <span className="ai-conf none" title="A IA não reconheceu esta compra">—</span>
  return (
    <span className="ai-cell">
      <span
        className={`ai-conf ${confTone(t.confidence)}`}
        title={`Confiança da IA na categoria sugerida: ${pct(t.confidence)}`}
      >
        {pct(t.confidence)}
      </span>
      <button className="ai-ok" onClick={onConfirm} title="Está certa: confirmar">
        <Check size={14} />
      </button>
    </span>
  )
}

function toBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result).split(',', 2)[1] ?? '')
    reader.onerror = () => reject(reader.error)
    reader.readAsDataURL(file)
  })
}

function ImportDialog({
  cards,
  initialCardId,
  onClose,
  onDone,
}: {
  cards: Card[]
  initialCardId: number | null
  onClose: () => void
  onDone: (inv: Invoice) => void
}) {
  const { category } = useCatalog()
  const [cardId, setCardId] = useState<number>(initialCardId ?? cards[0].id)
  const [file, setFile] = useState<File | null>(null)
  const [preview, setPreview] = useState<ImportPreview | null>(null)
  const [ym, setYm] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [dragging, setDragging] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)

  const read = async (f: File, forCard = cardId) => {
    setFile(f)
    setPreview(null)
    setError('')
    setBusy(true)
    try {
      const pv = await api.invoices.preview(forCard, f.name, await toBase64(f))
      setPreview(pv)
      setYm(pv.ym)
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const confirmImport = async () => {
    if (!preview || !file) return
    setBusy(true)
    setError('')
    try {
      onDone(await api.invoices.import(cardId, ym, file.name, preview.rows))
    } catch (err) {
      setError((err as Error).message)
      setBusy(false)
    }
  }

  const suggested = useMemo(() => preview?.rows.filter((r) => r.category_id != null).length ?? 0, [preview])
  const confident = useMemo(
    () => preview?.rows.filter((r) => r.confidence != null && r.confidence >= REVIEW_BELOW).length ?? 0,
    [preview],
  )
  const card = cards.find((c) => c.id === cardId)

  return (
    <Modal title="Importar fatura" onClose={onClose}>
      <div className="form">
        <div className="field">
          <span className="field-label">Cartão</span>
          <div className="card-pick">
            {cards.map((c) => (
              <button
                type="button"
                key={c.id}
                className={`card-pick-btn${c.id === cardId ? ' on' : ''}`}
                style={c.id === cardId ? { backgroundColor: c.color, color: textOn(c.color), borderColor: c.color } : undefined}
                onClick={() => {
                  setCardId(c.id)
                  if (file) read(file, c.id)
                }}
              >
                <CreditCard size={14} /> {c.name}
                {c.bank && <span className="card-pick-bank">· {c.bank}</span>}
              </button>
            ))}
          </div>
        </div>

        <div
          className={`dropzone${dragging ? ' over' : ''}${file ? ' has-file' : ''}`}
          onClick={() => inputRef.current?.click()}
          onDragOver={(e) => {
            e.preventDefault()
            setDragging(true)
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault()
            setDragging(false)
            const f = e.dataTransfer.files[0]
            if (f) read(f)
          }}
        >
          <FileUp size={26} />
          {file ? (
            <span>
              <strong>{file.name}</strong>
              <span className="muted small"> · clique para trocar</span>
            </span>
          ) : (
            <span>
              <strong>Escolha o arquivo da fatura</strong>
              <span className="muted small"> ou arraste aqui · OFX ou CSV</span>
            </span>
          )}
          <input
            ref={inputRef}
            type="file"
            accept=".ofx,.csv,.txt"
            hidden
            onChange={(e) => {
              const f = e.target.files?.[0]
              if (f) read(f)
              e.target.value = ''
            }}
          />
        </div>

        {busy && !preview && <Loading />}
        {error && <p className="alert">{error}</p>}

        {preview && (
          <>
            <div className="import-summary">
              <div>
                <span className="muted small">Fatura de</span>
                <div className="month-nav small-nav">
                  <button type="button" className="icon-btn" onClick={() => setYm(shiftYm(ym, -1))} title="Mês anterior">
                    <ChevronLeft size={16} />
                  </button>
                  <strong>{monthLabel(ym)}</strong>
                  <button type="button" className="icon-btn" onClick={() => setYm(shiftYm(ym, 1))} title="Próximo mês">
                    <ChevronRight size={16} />
                  </button>
                </div>
              </div>
              <div>
                <span className="muted small">Compras</span>
                <strong>{preview.rows.length}</strong>
              </div>
              <div>
                <span className="muted small">Total</span>
                <strong className="neg">{money(preview.total_cents)}</strong>
              </div>
            </div>
            <p className="form-note">
              O mês é o do <strong>vencimento</strong> da fatura; confira acima. Pagamentos da fatura anterior foram ignorados.
              {suggested > 0 &&
                ` A IA classificou ${suggested} de ${preview.rows.length} compra(s)${confident ? `, ${confident} com confiança alta` : ''}; as outras ficam em “Conferir”.`}
              {preview.exists && ym === preview.ym && (
                <>
                  {' '}
                  <strong>
                    Já existe fatura de {card?.name} em {monthLabel(ym)}: ela será substituída, mantendo as categorias já
                    marcadas.
                  </strong>
                </>
              )}
            </p>
            <div className="preview-list">
              {preview.rows.map((r, i) => {
                const cat = category(r.category_id)
                return (
                  <div className="preview-row" key={i}>
                    <span className="muted">{shortDate(r.date)}</span>
                    <span className="preview-desc">
                      {r.description}
                      {r.installment && <span className="muted small"> · {r.installment}</span>}
                    </span>
                    <span>
                      {cat && (
                        <span
                          className="account-chip mini"
                          style={{ backgroundColor: cat.color, color: textOn(cat.color) }}
                          title={r.confidence != null ? `Confiança da IA: ${pct(r.confidence)}` : undefined}
                        >
                          {cat.name}
                          {r.confidence != null && <span className="chip-conf"> {pct(r.confidence)}</span>}
                        </span>
                      )}
                    </span>
                    <span className={`num${r.amount_cents < 0 ? ' pos' : ''}`}>{money(r.amount_cents)}</span>
                  </div>
                )
              })}
            </div>
          </>
        )}

        <div className="form-actions">
          <button type="button" className="btn ghost" onClick={onClose}>
            Cancelar
          </button>
          <button type="button" className="btn primary" disabled={!preview || busy} onClick={confirmImport}>
            {busy && preview ? 'Importando…' : 'Importar'}
          </button>
        </div>
      </div>
    </Modal>
  )
}
