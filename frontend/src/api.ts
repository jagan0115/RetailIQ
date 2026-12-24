import { useQuery } from '@tanstack/react-query'

export type User = { email: string; role: 'admin' | 'analyst' }
export type Auth = User & { access_token: string }
export type Dataset = {
  id: number
  source: string
  kind: 'uci' | 'demo' | 'upload'
  row_count: number
  created_at: string
  start_date: string
  end_date: string
  metadata_json: Record<string, number | string>
}
export type Product = { name: string; id: string }
export type Catalog = {
  dataset: Dataset | null
  countries: string[]
  products: Product[]
}
export type Scope = {
  start: string
  end: string
  country: string
  product_id: string
}
export type Metrics = {
  revenue: number
  orders: number
  units: number
  customers: number
  aov: number
  returning_rate: number | null
  cancellation_rate: number | null
  return_rate: number | null
  net: number
  estimated_profit: number
  cancellations: number
  returns: number
}
export type BusinessInsight = {
  metric: 'revenue' | 'units' | 'repeat' | 'retention'
  before: number | null
  after: number | null
  change: number | null
  highlight: boolean
  explanation: string
}
export type Sales = {
  insights: BusinessInsight[]
  start: string
  end: string
  prior_start: string
  prior_end: string
  comparable: boolean
  metrics: Metrics
  previous: Metrics
  growth: number | null
  trend: (Metrics & { date: string; previous: number | null })[]
  products: (Product & { units: number; revenue: number })[]
  countries: { name: string; revenue: number; orders: number }[]
  heatmap: number[][]
}
export type Order = {
  id: string
  date: string
  customer_id: string | null
  kind: string
  country: string
  units: number
  revenue: number
}
export type Evaluation = {
  model: string
  mae: number
  rmse: number
  wape: number | null
}
export type Run = Evaluation & {
  id: string
  product_id: string
  trained_at: string
  drift: boolean
  p_value: number
  fold_days: number
  artifact: string
}
export type Point = { date: string; units: number }
export type Explanation = {
  run_id: string
  model: string
  method: 'SHAP' | 'Rule'
  rule: string | null
  dates: string[]
  predictions: number[]
  base: number | null
  adjustments: number[]
  drivers: {
    feature: string
    label: string
    inputs: number[]
    effects: number[]
    mean_absolute: number
  }[]
}
export type Forecast = {
  name: string
  history: Point[]
  forecast: (Point & { lower: number; upper: number })[]
  total: number
  run: Run | null
  runs: Run[]
  evaluations: (Evaluation & {
    selected: boolean
    validation_mae: number
    params: object
  })[]
  training: boolean
}
export type Stock = {
  product_id: string
  name: string
  abc: string
  on_hand: number
  lead_time: number
  holding_cost: number
  order_cost: number
  service_level: number
  unit_cost: number
  model: string
  daily_demand: number
  safety_stock: number
  reorder_point: number
  eoq: number
  risk: number
  turnover: number | null
  coverage: number | null
  status: string
  recommended: number
}
export type Plan = {
  price: number | null
  requested: number
  sold: number
  lost: number
  order: number
  risk: number
  lead_days: number
  revenue: number | null
  gross_profit: number | null
  holding: number
  ordering: number
  contribution: number | null
}
export type Simulation = Stock & {
  baseline: Plan
  scenario: Plan
  demand_factor: number
  simulation: (Point & {
    without_order: number
    lost: number
    original: number
  })[]
  lost_units: number
  lost_without_order: number
}
export type Page<T> = { items: T[]; total: number }
export type Customer = {
  customer_id: string
  segment: string
  recency: number
  frequency: number
  monetary: number
}
export type Customers = Page<Customer> & {
  matched: number
  repeat_rate: number
  avg_spend: number
  k: number
  silhouette: number | null
  elbow_k: number | null
  elbow: { k: number; inertia: number; silhouette: number }[]
  segments: {
    name: string
    count: number
    recency: number
    frequency: number
    monetary: number
  }[]
  cohorts: { month: string; size: number; rates: (number | null)[] }[]
}
export type Rule = {
  antecedent: string
  consequent: string
  pair_count: number
  support: number
  confidence: number
  lift: number
}
export type Alert = {
  id: number
  date: string
  kind: string
  subject: string
  reason: string
  score: number
  severity: string
  acknowledged: boolean
}
export type Alerts = Page<Alert> & {
  open: number
  high: number
  kinds: string[]
}
export type Answer = {
  answer: string
  source: string
  start: string
  end: string
  rows: Record<string, string | number>[]
}
export const params = (fields: Record<string, string | number | undefined>) => {
  const query = new URLSearchParams()
  Object.entries(fields).forEach(([k, v]) => {
    if (v !== undefined && v !== '') query.set(k, String(v))
  })
  return '?' + query.toString()
}
export async function request<T>(path: string, body?: unknown, download = false): Promise<T> {
  const token = sessionStorage.getItem('token')
  const headers = new Headers()
  if (token) headers.set('Authorization', 'Bearer ' + token)
  if (body !== undefined && !(body instanceof FormData))
    headers.set('Content-Type', 'application/json')
  const res = await fetch('/api' + path, {
    headers,
    method: body === undefined ? 'GET' : 'POST',
    body: body instanceof FormData ? body : JSON.stringify(body),
  })
  if (!res.ok) {
    if (res.status === 401 && path != '/auth/login') window.dispatchEvent(new Event('logout'))
    const error = await res.json().catch(() => null)
    throw new Error(error?.detail || 'The service is unavailable. Try again.')
  }
  if (download) return (await res.blob()) as T
  return res.json()
}
export function useData<T>(path: string, enabled = true) {
  return useQuery<T>({
    queryKey: [path],
    queryFn: () => request<T>(path),
    enabled,
  })
}
export const money = (n: number, dec = 0) =>
  n.toLocaleString('en-GB', {
    style: 'currency',
    currency: 'GBP',
    maximumFractionDigits: dec,
    minimumFractionDigits: dec,
  })
export const number = (n: number | null, dec = 0) =>
  n == null ? '—' : n.toLocaleString('en-GB', { maximumFractionDigits: dec })
export const pct = (n: number | null, d = 1) => (n == null ? '—' : (100 * n).toFixed(d) + '%')
export const day = (d: string, year = true) =>
  new Date(d.slice(0, 10) + 'T00:00:00Z').toLocaleDateString('en-GB', {
    day: 'numeric',
    month: 'short',
    year: year ? 'numeric' : undefined,
    timeZone: 'UTC',
  })
export const shift = (d: string, n: number) =>
  new Date(new Date(d).valueOf() + n * 86400000).toISOString().slice(0, 10)
export const go = (page: string) => {
  window.location.hash = page
}
export const label = (ds: Dataset) =>
  ({
    uci: 'UCI Online Retail',
    demo: 'Simulated demo',
    upload: 'Uploaded data',
  })[ds.kind]
