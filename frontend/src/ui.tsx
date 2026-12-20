import { useEffect, useRef, useState, type ReactNode } from 'react'
import {
  ChevronLeft,
  ChevronRight,
  Download,
  LoaderCircle,
  Search,
  Inbox,
  TriangleAlert,
  X,
} from 'lucide-react'
import { request, number, type Product } from './api'

export function State({
  error,
  empty,
  retry,
}: {
  error?: Error | null
  empty?: string
  retry?: () => unknown
}) {
  return (
    <div className="state" role="status">
      {error ? (
        <>
          <TriangleAlert />
          {error.message}
          {retry && <button onClick={retry}>Try again</button>}
        </>
      ) : empty ? (
        <>
          <Inbox />
          {empty}
        </>
      ) : (
        <>
          <LoaderCircle className="animate-spin" />
          Loading data…
        </>
      )}
    </div>
  )
}
export function Heading({
  title,
  sub,
  children,
}: {
  title: string
  sub: ReactNode
  children?: ReactNode
}) {
  return (
    <header className="pagehead">
      <div>
        <h1>{title}</h1>
        <div className="sub">{sub}</div>
      </div>
      <div className="actions">{children}</div>
    </header>
  )
}
export function Card({
  title,
  sub,
  extra,
  children,
  cls = '',
}: {
  title: string
  sub?: ReactNode
  extra?: ReactNode
  children: ReactNode
  cls?: string
}) {
  return (
    <section className={'card ' + cls}>
      <div className="card-head">
        <div>
          <h2>{title}</h2>
          {sub && <p>{sub}</p>}
        </div>
        {extra}
      </div>
      {children}
    </section>
  )
}
export function Stats({ items }: { items: [string, ReactNode, ReactNode?][] }) {
  return (
    <div className="stats" style={{ '--n': items.length } as React.CSSProperties}>
      {items.map(([title, value, sub]) => (
        <section key={title} className="card metric">
          <span>{title}</span>
          <strong>{value}</strong>
          {sub && <small>{sub}</small>}
        </section>
      ))}
    </div>
  )
}
export function Tabs<T extends string>({
  values,
  value,
  set,
}: {
  values: readonly T[]
  value: T
  set: (v: T) => void
}) {
  return (
    <div className="tabs">
      {values.map((v) => (
        <button key={v} aria-pressed={value === v} onClick={() => set(v)}>
          {v}
        </button>
      ))}
    </div>
  )
}
export function Table({
  headers,
  rows,
  empty = 'No matching records.',
}: {
  headers: string[]
  rows: ReactNode[][]
  empty?: string
}) {
  if (!rows.length) return <State empty={empty} />
  return (
    <div className="overflow-x-auto">
      <table>
        <thead>
          <tr>
            {headers.map((h) => (
              <th key={h}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              {r.map((v, j) => (
                <td key={j}>{v}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
export function Pager({
  page,
  set,
  total,
  size = 20,
}: {
  page: number
  set: (p: number) => void
  total: number
  size?: number
}) {
  if (total <= size) return null
  return (
    <div className="pager">
      <span>
        {number((page - 1) * size + 1)}–{number(Math.min(total, page * size))} of {number(total)}
      </span>
      <button aria-label="Previous page" onClick={() => set(page - 1)} disabled={page === 1}>
        <ChevronLeft />
      </button>
      <button aria-label="Next page" onClick={() => set(page + 1)} disabled={page * size >= total}>
        <ChevronRight />
      </button>
    </div>
  )
}
export function SearchBox({
  value,
  set,
  hint,
}: {
  value: string
  set: (s: string) => void
  hint: string
}) {
  const [text, edit] = useState(value)
  useEffect(() => {
    const timer = setTimeout(() => {
      if (value !== text) set(text)
    }, 320)
    return () => clearTimeout(timer)
  }, [text])
  return (
    <label className="search">
      <Search />
      <input
        aria-label={hint}
        maxLength={120}
        placeholder={hint}
        value={text}
        onChange={(e) => edit(e.target.value)}
      />
    </label>
  )
}
export function Selector({
  title,
  choices,
  value,
  set,
}: {
  title: string
  choices: string[]
  value: string
  set: (s: string) => void
}) {
  return (
    <select aria-label={title} value={value} onChange={(e) => set(e.target.value)}>
      <option value="">{title}</option>
      {choices.map((c) => (
        <option key={c}>{c}</option>
      ))}
    </select>
  )
}
export function ProductPicker({
  products,
  value,
  set,
}: {
  products: Product[]
  value: string
  set: (id: string) => void
}) {
  const [q, edit] = useState(''),
    [open, toggle] = useState(false)
  const matches = products
    .filter((p) => (p.name + ' ' + p.id).toLowerCase().includes(q.toLowerCase()))
    .slice(0, 60)
  return (
    <div
      className="popover"
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) toggle(false)
      }}
      onKeyDown={(e) => {
        if (e.key === 'Escape') toggle(false)
      }}
    >
      <button
        className="pick"
        aria-expanded={open}
        onClick={() => {
          edit('')
          toggle(!open)
        }}
      >
        <Search />
        <span>{products.find((p) => p.id === value)?.name || 'All products'}</span>
      </button>
      {open && (
        <div className="menu product-list">
          <input
            autoFocus
            aria-label="Find product"
            placeholder="Search name or SKU"
            value={q}
            onChange={(e) => edit(e.target.value)}
          />
          <button
            onClick={() => {
              set('')
              toggle(false)
            }}
          >
            All products
          </button>
          {matches.map((p) => (
            <button
              key={p.id}
              onClick={() => {
                set(p.id)
                toggle(false)
              }}
            >
              {p.name}
              <small>{p.id}</small>
            </button>
          ))}
          {!matches.length && <p>No products found</p>}
        </div>
      )}
    </div>
  )
}
export function Modal({
  title,
  close,
  children,
}: {
  title: string
  close: () => void
  children: ReactNode
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const el = ref.current!
    el.showModal()
    return () => el.close()
  }, [])
  return (
    <dialog
      ref={ref}
      onCancel={close}
      onClick={(e) => {
        if (e.target === e.currentTarget) close()
      }}
      aria-label={title}
    >
      <div className="modal-inner">
        <div className="flex items-center justify-between gap-3">
          <h2>{title}</h2>
          <button aria-label="Close" className="icon" onClick={close}>
            <X />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  )
}
export function Export({
  report,
  query = '',
  format,
}: {
  report: string
  query?: string
  format?: string
}) {
  const [open, toggle] = useState(false),
    [busy, run] = useState(''),
    [error, fail] = useState('')
  async function save(fmt: string) {
    fail('')
    run(fmt)
    toggle(false)
    try {
      const file = await request<Blob>('/reports/' + report + '.' + fmt + query, undefined, true)
      const a = document.createElement('a')
      a.href = URL.createObjectURL(file)
      a.download = 'RetailIQ-' + report + '.' + fmt
      a.click()
      setTimeout(() => URL.revokeObjectURL(a.href), 30000)
    } catch (e) {
      fail((e as Error).message)
    } finally {
      run('')
    }
  }
  return (
    <div
      className="popover"
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) toggle(false)
      }}
      onKeyDown={(e) => {
        if (e.key === 'Escape') toggle(false)
      }}
    >
      <button
        className={format ? '' : 'primary'}
        aria-label={'Export ' + report + ' ' + (format || 'report')}
        onClick={() => (format ? save(format) : toggle(!open))}
        disabled={!!busy}
      >
        {busy ? <LoaderCircle className="animate-spin" /> : <Download />}
        {format?.toUpperCase() || 'Export'}
      </button>
      {open && (
        <div className="menu">
          {['csv', 'xlsx', 'pdf'].map((f) => (
            <button key={f} onClick={() => save(f)}>
              {f.toUpperCase()}
            </button>
          ))}
        </div>
      )}
      {error && (
        <button className="error" onClick={() => fail('')}>
          {error}
          <X />
        </button>
      )}
    </div>
  )
}
export const chartAxis = {
  tick: { fontSize: 11, fill: 'var(--muted)' },
  tickLine: false,
  axisLine: false,
}
export const tip = {
  border: '1px solid var(--line)',
  backgroundColor: 'var(--card)',
  borderRadius: 10,
  color: 'var(--text)',
  fontSize: 12,
  boxShadow: '0 6px 20px #1112',
}
