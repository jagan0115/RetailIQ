import { StrictMode, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import {
  QueryClient,
  QueryClientProvider,
  useMutation,
  useQueryClient,
} from '@tanstack/react-query'
import {
  LayoutDashboard,
  ChartSpline,
  Users,
  Boxes,
  ChartColumnIncreasing,
  ShoppingBasket,
  ShieldAlert,
  Sparkles,
  Files,
  Database,
  Settings as Cog,
  PanelLeft,
  ArrowRight,
  Bell,
  Moon,
  Sun,
  Search,
  LogOut,
  Eye,
  EyeOff,
  X,
} from 'lucide-react'
import '@fontsource-variable/inter'
import './style.css'
import {
  day,
  go,
  label,
  request,
  useData,
  type User,
  type Auth,
  type Catalog,
  type Scope,
  type Alerts,
} from './api'
import { Modal, State } from './ui'
import { Overview, initial } from './Sales'
import { Demand, Inventory } from './Planning'
import { People, Baskets, Review, Assistant } from './Intelligence'
import { Reports, Datasets, Settings } from './Admin'

const pages = [
  ['overview', 'Executive overview', LayoutDashboard, 'Workspace'],
  ['sales', 'Sales analytics', ChartColumnIncreasing],
  ['forecast', 'Demand forecasting', ChartSpline],
  ['inventory', 'Inventory', Boxes],
  ['customers', 'Customer intelligence', Users],
  ['basket', 'Market basket', ShoppingBasket],
  ['alerts', 'Anomaly detection', ShieldAlert],
  ['assistant', 'AI assistant', Sparkles],
  ['reports', 'Reports', Files, 'Management'],
  ['datasets', 'Datasets', Database],
  ['settings', 'Settings', Cog],
] as const
function Brand() {
  return (
    <div className="brand">
      <img src="/mark.svg" alt="" />
      <span>
        Retail<b>IQ</b>
      </span>
    </div>
  )
}
function Login({ enter }: { enter: (u: Auth) => void }) {
  const [visible, show] = useState(false)
  const login = useMutation({
    mutationFn: (form: FormData) => request<Auth>('/auth/login', Object.fromEntries(form)),
    onSuccess: enter,
  })
  return (
    <div className="login">
      <div className="poster">
        <Brand />
        <div>
          <div className="eyebrow">Retail &amp; supply chain intelligence</div>
          <h1>
            Know what sells.
            <br />
            Plan what’s next.
          </h1>
          <p>Explore sales, anticipate demand and make smarter inventory decisions.</p>
        </div>
        <svg aria-hidden="true" viewBox="0 -35 580 350" className="art">
          <defs>
            <pattern id="grid" width="100" height="56" patternUnits="userSpaceOnUse">
              <path d="M0 28 50 0 100 28 50 56Z" fill="none" stroke="#b4adff" opacity=".2" />
            </pattern>
            <linearGradient id="cube" x2="0" y2="1">
              <stop stopColor="#9d95ff" />
              <stop offset="1" stopColor="#6753ec" />
            </linearGradient>
          </defs>
          <path d="M0 -35h580v350H0z" fill="url(#grid)" />
          {[
            [75, 165, 35],
            [180, 205, 70],
            [285, 149, 100],
            [390, 93, 70],
            [495, 149, 138],
            [390, 205, 170],
            [285, 261, 72],
          ].map(([x, y, h], i) => (
            <g key={i} transform={'translate(' + x + ',' + y + ')'}>
              <path
                d={'M-49 0l49 28 49-28v-' + h + 'l-49 28-49-28Z'}
                fill={i === 5 ? '#27c7c5' : 'url(#cube)'}
              />
              <path d={'M0 28l49-28v-' + h + 'l-49 28Z'} fill="#22187d" opacity=".46" />
              <path
                d="M-49 0 0-28 49 0 0 28Z"
                transform={'translate(0,-' + h + ')'}
                fill={i === 5 ? '#91f6ed' : '#c6c1ff'}
              />
              <path d={'M-10 ' + (-h - 22) + 'l-13 7 49 28 13-7Z'} fill="#fff" opacity=".55" />
            </g>
          ))}
        </svg>
      </div>
      <div className="access">
        <form
          onSubmit={(e) => {
            e.preventDefault()
            login.mutate(new FormData(e.currentTarget))
          }}
        >
          <Brand />
          <h1>Sign in</h1>
          <p>Access your RetailIQ workspace.</p>
          <label>
            Email address
            <input
              name="email"
              type="email"
              autoComplete="username"
              required
              placeholder="you@company.com"
            />
          </label>
          <label>
            Password
            <div className="password">
              <input
                name="password"
                required
                type={visible ? 'text' : 'password'}
                autoComplete="current-password"
              />
              <button
                type="button"
                className="icon"
                aria-label={visible ? 'Hide password' : 'Show password'}
                onClick={() => show(!visible)}
              >
                {visible ? <EyeOff /> : <Eye />}
              </button>
            </div>
          </label>
          {login.error && (
            <p role="alert" className="error">
              {login.error.message}
            </p>
          )}
          <button className="primary" disabled={login.isPending}>
            {login.isPending ? 'Signing in…' : 'Sign in'} <ArrowRight />
          </button>
          <small>For local setup, use the credentials generated in your project’s .env file.</small>
        </form>
      </div>
    </div>
  )
}
function Workspace({
  user,
  logout,
  dark,
  toggle,
}: {
  user: User
  logout: () => void
  dark: boolean
  toggle: () => void
}) {
  const [page, select] = useState(location.hash.slice(1) || 'overview')
  const [compact, collapse] = useState(localStorage.getItem('compact') === 'true'),
    [drawer, open] = useState(false)
  const [search, find] = useState(false),
    [q, edit] = useState('')
  const [filters, set] = useState<Scope & { dataset?: number }>()
  const { data: catalog, error, refetch } = useData<Catalog>('/catalog')
  const alerts = useData<Alerts>('/alerts?size=1')
  const ds = catalog?.dataset
  const title = pages.find((i) => i[0] === page)?.[1] || 'Executive overview'
  const admin = user.role === 'admin'
  function navigate(id: string) {
    go(id)
    select(id)
    open(false)
    find(false)
    window.scrollTo(0, 0)
  }
  function searchOpen() {
    edit('')
    find(true)
  }
  useEffect(() => {
    const changed = () => {
      select(location.hash.slice(1) || 'overview')
      open(false)
      window.scrollTo(0, 0)
    }
    const key = (e: KeyboardEvent) => {
      if (e.key === 'Escape') open(false)
      if ((e.ctrlKey || e.metaKey) && e.key === 'k') {
        e.preventDefault()
        searchOpen()
      }
    }
    window.addEventListener('hashchange', changed)
    window.addEventListener('keydown', key)
    return () => {
      window.removeEventListener('hashchange', changed)
      window.removeEventListener('keydown', key)
    }
  }, [])
  function content() {
    if (!catalog) return <State error={error} retry={refetch} />
    if (page === 'settings')
      return <Settings user={user} dark={dark} toggle={toggle} logout={logout} />
    if (!ds || page === 'datasets') return <Datasets admin={admin} />
    switch (page) {
      case 'forecast':
        return <Demand products={catalog.products} admin={admin} />
      case 'inventory':
        return <Inventory />
      case 'customers':
        return <People />
      case 'basket':
        return <Baskets />
      case 'alerts':
        return <Review />
      case 'assistant':
        return <Assistant />
      case 'reports':
        return <Reports />
      default: {
        const { dataset, ...scope } =
          filters?.dataset === ds.id ? filters : { ...initial(ds), dataset: ds.id }
        return (
          <Overview
            catalog={catalog}
            scope={scope}
            change={(s) => set({ ...s, dataset: ds.id })}
            detail={page === 'sales'}
          />
        )
      }
    }
  }
  const term = q.trim().toLowerCase()
  const links = pages.filter(([, name]) => name.toLowerCase().includes(term))
  const products = term
    ? catalog?.products
        .filter((p) => (p.name + ' ' + p.id).toLowerCase().includes(term))
        .slice(0, 8) || []
    : []
  return (
    <div className={'shell ' + (compact ? 'compact ' : '') + (drawer ? 'expanded' : '')}>
      {drawer && <button className="scrim" aria-label="Close menu" onClick={() => open(false)} />}
      <aside>
        <Brand />
        <button className="dismiss icon" aria-label="Close navigation" onClick={() => open(false)}>
          <X />
        </button>
        <nav>
          {pages.map(([id, name, Icon, group]) => (
            <div key={id}>
              {group && <div className="group">{group}</div>}
              <a
                href={'#' + id}
                aria-label={name}
                title={name}
                aria-current={page === id ? 'page' : undefined}
                onClick={() => open(false)}
              >
                <Icon />
                <span>{name}</span>
                {id === 'assistant' && <span className="new">AI</span>}
              </a>
            </div>
          ))}
        </nav>
        <div className="profile">
          <div>{user.email.slice(0, 2).toUpperCase()}</div>
          <span>
            <b>{admin ? 'Administrator' : 'Analyst'}</b>
            <small title={user.email}>{user.email}</small>
          </span>
          <button className="icon" aria-label="Sign out" onClick={logout}>
            <LogOut />
          </button>
        </div>
      </aside>
      <div className="body">
        <div className="top">
          <button
            className="icon"
            aria-label="Toggle navigation"
            onClick={() => {
              if (matchMedia('(max-width: 960px)').matches) open(!drawer)
              else {
                localStorage.setItem('compact', String(!compact))
                collapse(!compact)
              }
            }}
          >
            <PanelLeft />
          </button>
          <div className="crumb">
            Workspace <span>/</span> <b>{title}</b>
          </div>
          <button className="command" aria-label="Search workspace" onClick={searchOpen}>
            <Search />
            <span>Search workspace</span>
            <kbd>Ctrl K</kbd>
          </button>
          <button className="icon" aria-label={dark ? 'Light mode' : 'Dark mode'} onClick={toggle}>
            {dark ? <Sun /> : <Moon />}
          </button>
          <button className="icon bell" aria-label="Open alerts" onClick={() => navigate('alerts')}>
            <Bell />
            {!!alerts.data?.open && <i />}
          </button>
        </div>
        <main key={ds?.id}>
          {ds && (
            <button
              className="source"
              onClick={() => navigate('datasets')}
              title="View data provenance"
            >
              <i />
              {label(ds)} <span>·</span> Through {day(ds.end_date)}
            </button>
          )}
          {content()}
        </main>
      </div>
      {search && (
        <Modal title="Search workspace" close={() => find(false)}>
          <input
            autoFocus
            type="search"
            placeholder="Page, product or SKU"
            aria-label="Page, product or SKU"
            value={q}
            onChange={(e) => edit(e.target.value)}
          />
          <div className="results">
            {links.map(([id, name, Icon]) => (
              <button key={id} onClick={() => navigate(id)}>
                <Icon />
                {name}
              </button>
            ))}
            {ds &&
              products.map((p) => (
                <button
                  key={p.id}
                  onClick={() => {
                    set({ ...initial(ds), start: ds.start_date, product_id: p.id, dataset: ds.id })
                    navigate('sales')
                  }}
                >
                  {p.name}
                  <small>{p.id}</small>
                </button>
              ))}
            {!links.length && !products.length && <p>No results</p>}
          </div>
        </Modal>
      )}
    </div>
  )
}
const client = new QueryClient({
  defaultOptions: { queries: { retry: false, staleTime: 60000, refetchOnWindowFocus: false } },
})
function App() {
  const cache = useQueryClient()
  const [dark, set] = useState(localStorage.getItem('theme') === 'dark')
  const [signed, sign] = useState(!!sessionStorage.getItem('token'))
  const { data: user, error, refetch } = useData<User>('/auth/me', signed)
  function logout() {
    sessionStorage.removeItem('token')
    sign(false)
    cache.clear()
    go('overview')
  }
  useEffect(() => {
    window.addEventListener('logout', logout)
    return () => window.removeEventListener('logout', logout)
  }, [])
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
    localStorage.setItem('theme', dark ? 'dark' : 'light')
  }, [dark])
  return !signed ? (
    <Login
      enter={(u) => {
        sessionStorage.setItem('token', u.access_token)
        sign(true)
      }}
    />
  ) : user ? (
    <Workspace user={user} dark={dark} toggle={() => set(!dark)} logout={logout} />
  ) : (
    <State error={error} retry={refetch} />
  )
}
createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={client}>
      <App />
    </QueryClientProvider>
  </StrictMode>,
)
