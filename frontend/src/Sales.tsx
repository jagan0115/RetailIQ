import { useState } from 'react'
import { BusinessInsights } from './DecisionSupport'
import {
  Area,
  AreaChart,
  CartesianGrid,
  Cell,
  Line,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  ComposedChart,
} from 'recharts'
import {
  ArrowDownRight,
  ArrowUpRight,
  ArrowRight,
  CalendarDays,
  ChevronDown,
  Globe2,
  Package,
  ShoppingCart,
  Users,
  Wallet,
} from 'lucide-react'
import {
  useData,
  money,
  number,
  pct,
  day,
  params,
  go,
  shift,
  type Catalog,
  type Dataset,
  type Sales,
  type Scope,
  type Page,
  type Order,
} from './api'
import {
  Heading,
  State,
  Card,
  Table,
  Pager,
  SearchBox,
  Stats,
  Export,
  Modal,
  ProductPicker,
  Tabs,
  chartAxis,
  tip,
} from './ui'

const colours = ['#6555ed', '#17b8ac', '#ffaf51', '#4b9af8', '#ef789a', '#adb7ce']
export const initial = (ds: Dataset): Scope => ({
  start: [ds.start_date, shift(ds.end_date, -89)].sort().at(-1)!,
  end: ds.end_date,
  country: '',
  product_id: '',
})
function Filters({
  value,
  set,
  catalog,
}: {
  value: Scope
  set: (s: Scope) => void
  catalog: Catalog
}) {
  const ds = catalog.dataset!
  const [open, toggle] = useState(false)
  const [draft, edit] = useState(value)
  return (
    <>
      <button
        onClick={() => {
          edit(value)
          toggle(true)
        }}
      >
        <CalendarDays />
        {day(value.start, value.start.slice(0, 4) !== value.end.slice(0, 4))} – {day(value.end)}
        <ChevronDown />
      </button>
      <label className="market">
        <Globe2 />
        <select
          aria-label="Country"
          value={value.country}
          onChange={(e) => set({ ...value, country: e.target.value })}
        >
          <option value="">All countries</option>
          {catalog.countries.map((c) => (
            <option key={c}>{c}</option>
          ))}
        </select>
      </label>
      <ProductPicker
        products={catalog.products}
        value={value.product_id}
        set={(v) => set({ ...value, product_id: v })}
      />
      {open && (
        <Modal title="Sales period" close={() => toggle(false)}>
          <p>Dates are relative to the last observation in the dataset.</p>
          <div className="actions">
            {[7, 30, 90, 0].map((n) => (
              <button
                key={n}
                onClick={() =>
                  edit({
                    ...value,
                    start: n
                      ? [ds.start_date, shift(ds.end_date, 1 - n)].sort().at(-1)!
                      : ds.start_date,
                    end: ds.end_date,
                  })
                }
              >
                {n ? n + ' days' : 'All dates'}
              </button>
            ))}
          </div>
          <form
            onSubmit={(e) => {
              e.preventDefault()
              set(draft)
              toggle(false)
            }}
          >
            <div className="form-grid">
              {(['start', 'end'] as const).map((key) => (
                <label key={key}>
                  {key === 'start' ? 'From' : 'Through'}
                  <input
                    required
                    type="date"
                    min={key === 'end' ? draft.start : ds.start_date}
                    max={key === 'start' ? draft.end : ds.end_date}
                    value={draft[key]}
                    onChange={(e) => edit({ ...draft, [key]: e.target.value })}
                  />
                </label>
              ))}
            </div>
            <button className="primary mt-5">Apply dates</button>
          </form>
        </Modal>
      )}
      <Export report="sales" query={params(value)} />
    </>
  )
}

export function Kpis({ data }: { data: Sales }) {
  const fields = [
    ['revenue', 'Total revenue', Wallet],
    ['orders', 'Total orders', ShoppingCart],
    ['units', 'Units sold', Package],
    ['customers', 'Active customers', Users],
  ] as const
  return (
    <div className="stats">
      {fields.map(([key, title, Icon], i) => {
        const val = data.metrics[key],
          prev = data.previous[key],
          change = data.comparable && prev ? val / prev - 1 : null
        const color = colours[[0, 1, 2, 3][i]]
        return (
          <section
            key={key}
            className="card kpi"
            style={{ '--tone': color } as React.CSSProperties}
          >
            <div className="kpi-label">
              <i>
                <Icon />
              </i>
              {title}
            </div>
            <strong>{i === 0 ? money(val) : number(val)}</strong>
            <div className="kpi-foot">
              {change === null ? (
                <span className="no-prior">No comparison</span>
              ) : (
                <>
                  <em className={change < 0 ? 'bad' : 'good'}>
                    {change < 0 ? <ArrowDownRight /> : <ArrowUpRight />}
                    {pct(Math.abs(change))}
                  </em>
                  <small>vs prior</small>
                </>
              )}
            </div>
            <div className="spark" aria-hidden="true">
              <ResponsiveContainer>
                <AreaChart data={data.trend} margin={{ left: 0, right: 0, bottom: 0, top: 6 }}>
                  <defs>
                    <linearGradient id={key} x1="0" x2="0" y1="0" y2="1">
                      <stop offset="0" stopColor={color} stopOpacity=".27" />
                      <stop offset="1" stopColor={color} stopOpacity="0" />
                    </linearGradient>
                  </defs>
                  <YAxis hide domain={['dataMin', 'dataMax']} />
                  <Area
                    dataKey={key}
                    type="monotone"
                    strokeWidth={2}
                    stroke={color}
                    fill={'url(#' + key + ')'}
                    isAnimationActive={false}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </section>
        )
      })}
    </div>
  )
}
const intervals = ['Daily', 'Weekly', 'Monthly'] as const
function Trend({
  data,
  period,
  set,
}: {
  data: Sales
  period: (typeof intervals)[number]
  set: (v: (typeof intervals)[number]) => void
}) {
  return (
    <Card
      title="Revenue trend"
      cls="trend"
      extra={<Tabs values={intervals} value={period} set={set} />}
    >
      <div className="legend">
        <span>
          <i />
          Revenue
        </span>
        {data.comparable && (
          <span title={day(data.prior_start) + ' – ' + day(data.prior_end)}>
            <i className="dashed" />
            Previous period
          </span>
        )}
      </div>
      <div className="chart">
        <ResponsiveContainer>
          <ComposedChart data={data.trend} margin={{ top: 12, right: 14, left: -2, bottom: 0 }}>
            <defs>
              <linearGradient id="revenue-fill" x1="0" x2="0" y1="0" y2="1">
                <stop offset="0" stopColor="#7664fd" stopOpacity={0.28} />
                <stop offset="1" stopColor="#7664fd" stopOpacity={0.015} />
              </linearGradient>
            </defs>
            <CartesianGrid vertical={false} stroke="var(--line)" strokeDasharray="4 4" />
            <XAxis
              {...chartAxis}
              dataKey="date"
              tickMargin={10}
              minTickGap={24}
              tickFormatter={(v) => day(v, false)}
            />
            <YAxis
              {...chartAxis}
              width={60}
              tickMargin={8}
              tickFormatter={(v) =>
                v >= 1e6
                  ? '£' + number(v / 1e6, 1) + 'm'
                  : v >= 1000
                    ? '£' + number(v / 1000, 1) + 'k'
                    : '£' + number(v)
              }
            />
            <Tooltip
              contentStyle={tip}
              labelFormatter={(v) => day(String(v))}
              formatter={(v) => money(Number(v), 2)}
            />
            {data.comparable && (
              <Line
                name="Previous period"
                type="monotone"
                dataKey="previous"
                stroke="#94a4c4"
                dot={false}
                strokeWidth={2}
                strokeDasharray="5 5"
              />
            )}
            <Area
              name="Revenue"
              dataKey="revenue"
              type="monotone"
              fill="url(#revenue-fill)"
              stroke="#6955f4"
              strokeWidth={3}
              dot={data.trend.length < 3}
              activeDot={{ r: 5 }}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </Card>
  )
}
function Markets({ data }: { data: Sales }) {
  const items = data.countries.slice(0, 5)
  if (data.countries.length > 5)
    items.push({
      name: 'Other',
      revenue: data.countries.slice(5).reduce((s, c) => s + c.revenue, 0),
      orders: 0,
    })
  return (
    <Card title="Revenue by country" cls="donut-card">
      <div className="donut">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={items}
              dataKey="revenue"
              nameKey="name"
              startAngle={90}
              endAngle={-270}
              innerRadius="71%"
              outerRadius="98%"
              stroke="var(--card)"
              strokeWidth={2}
              cornerRadius={3}
            >
              {items.map((c, i) => (
                <Cell key={c.name} fill={colours[i]} />
              ))}
            </Pie>
            <Tooltip
              contentStyle={tip}
              itemStyle={{ color: 'var(--text)' }}
              formatter={(v) => money(Number(v), 2)}
            />
          </PieChart>
        </ResponsiveContainer>
        <div>
          <strong>{data.countries.length}</strong>
          <small>Markets</small>
        </div>
      </div>
      <div className="countries">
        {items.map((c, i) => (
          <div key={c.name} title={money(c.revenue, 2)}>
            <i style={{ background: colours[i] }} />
            {c.name}
            <b>{pct(c.revenue / data.metrics.revenue)}</b>
          </div>
        ))}
      </div>
    </Card>
  )
}
function Heat({ data }: { data: Sales }) {
  const peak = Math.max(1, ...data.heatmap.flat())
  const hours = Array.from({ length: 24 }, (_, i) => i).filter((i) =>
    data.heatmap.some((d) => d[i] > 0),
  )
  const cols = Array.from(
    { length: Math.max(8, hours.at(-1)! - hours[0] + 1) },
    (_, i) => Math.min(hours[0], 16) + i,
  )
  return (
    <Card title="Sales heatmap" sub="Gross revenue by day and local hour">
      <div
        className="heat"
        style={{ gridTemplateColumns: '32px repeat(' + cols.length + ', 1fr)' }}
      >
        <span />
        {cols.map((h) => (
          <small key={h}>{h % 2 === 0 ? h : ''}</small>
        ))}
        {data.heatmap.map((row, d) => {
          const dow = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'][d]
          return [
            <small key={dow}>{dow}</small>,
            ...cols.map((h) => (
              <div
                key={dow + h}
                title={dow + ' ' + h + ':00 · ' + money(row[h], 2)}
                style={{
                  backgroundColor:
                    'rgba(105,85,244,' + (0.055 + 0.945 * Math.sqrt(row[h] / peak)) + ')',
                }}
              />
            )),
          ]
        })}
      </div>
      <div className="legend justify-end">
        Less{' '}
        {[0.08, 0.26, 0.5, 0.75, 1].map((a) => (
          <b key={a} style={{ opacity: a }} />
        ))}{' '}
        More
      </div>
    </Card>
  )
}
function Orders({ scope }: { scope: Scope }) {
  const [page, set] = useState(1),
    [q, search] = useState('')
  const { data, error, refetch } = useData<Page<Order>>('/orders' + params({ ...scope, q, page }))
  return (
    <Card
      title="Order ledger"
      sub="Credits are signed here. Filtered invoices show only matching lines."
      extra={
        <SearchBox
          hint="Invoice or customer"
          value={q}
          set={(v) => {
            search(v)
            set(1)
          }}
        />
      }
    >
      {!data ? (
        <State error={error} retry={refetch} />
      ) : (
        <>
          <Table
            headers={['Invoice', 'Date', 'Country', 'Buyer', 'Type', 'Units', 'Value']}
            rows={data.items.map((r) => [
              r.id,
              day(r.date),
              r.country,
              r.customer_id || 'Anonymous',
              <em className={r.kind === 'sale' ? 'good' : 'warn'}>{r.kind}</em>,
              r.units,
              money(r.kind === 'sale' ? r.revenue : -r.revenue, 2),
            ])}
          />
          <Pager total={data.total} page={page} set={set} size={15} />
        </>
      )}
    </Card>
  )
}
export function Overview({
  catalog,
  detail,
  scope,
  change,
}: {
  catalog: Catalog
  detail: boolean
  scope: Scope
  change: (s: Scope) => void
}) {
  const [period, set] = useState<(typeof intervals)[number]>('Weekly')
  const { data, error, refetch } = useData<Sales>(
    '/sales' + params({ ...scope, interval: period.toLowerCase() }),
  )
  const m = data?.metrics
  return (
    <>
      <Heading
        title={detail ? 'Sales analytics' : 'Executive overview'}
        sub={
          detail
            ? 'Gross sales, credits and order-level performance.'
            : 'Track sales performance across products and markets.'
        }
      >
        <Filters value={scope} set={change} catalog={catalog} />
      </Heading>
      {!data || !m ? (
        <State error={error} retry={refetch} />
      ) : (
        <>
          <Kpis data={data} />
          <BusinessInsights data={data} />
          {detail && (
            <>
              <Stats
                items={[
                  ['Average order value', money(m.aov, 2)],
                  ['Repeat buyers', pct(m.returning_rate), 'Identified customers'],
                  [
                    'Cancellations',
                    pct(m.cancellation_rate),
                    number(m.cancellations) + ' invoices',
                  ],
                  ['Returns', pct(m.return_rate), number(m.returns) + ' invoices'],
                ]}
              />
              <Stats
                items={[
                  ['Net sales', money(m.net, 2), 'Gross less credits'],
                  [
                    'Est. gross profit',
                    money(m.estimated_profit, 2),
                    'Simulated unit costs · before credits',
                  ],
                  [
                    'Revenue growth',
                    pct(data.growth),
                    data.comparable ? 'Against equal prior period' : 'No complete prior period',
                  ],
                ]}
              />
            </>
          )}
          {!m.orders ? (
            <State empty="No sales in this selection. Try a different product, country or period." />
          ) : (
            <>
              <div className="split">
                <Trend data={data} period={period} set={set} />
                <Markets data={data} />
              </div>
              <div className="split">
                <Card
                  title="Top products"
                  sub="Ranked by gross revenue"
                  extra={
                    !detail ? (
                      <button className="link" onClick={() => go('sales')}>
                        View sales <ArrowRight />
                      </button>
                    ) : null
                  }
                >
                  <Table
                    headers={['Product', 'Units sold', 'Revenue', 'Share']}
                    rows={data.products.slice(0, detail ? 25 : 5).map((p, i) => [
                      <button
                        className="product-link"
                        onClick={() => change({ ...scope, product_id: p.id })}
                      >
                        <span>{i + 1}</span>
                        <div title={p.name}>
                          {p.name.toLowerCase()}
                          <small>{p.id}</small>
                        </div>
                      </button>,
                      number(p.units),
                      money(p.revenue, 2),
                      pct(p.revenue / m.revenue),
                    ])}
                  />
                </Card>
                <div className="stack">
                  <Heat data={data} />
                  {detail && (
                    <Card title="All markets">
                      <Table
                        headers={['Country', 'Orders', 'Revenue']}
                        rows={data.countries.map((m) => [
                          m.name,
                          number(m.orders),
                          money(m.revenue),
                        ])}
                      />
                    </Card>
                  )}
                </div>
              </div>
            </>
          )}
          {detail && <Orders key={JSON.stringify(scope)} scope={scope} />}
          <p className="note">
            GBP · Gross merchandise sales exclude credits.{' '}
            {data.comparable
              ? 'Compared with ' + day(data.prior_start) + ' – ' + day(data.prior_end) + '.'
              : 'Comparison needs a complete previous period.'}{' '}
            {detail &&
              'Repeat rate uses buyers with multiple orders in range. Credit rates use all qualifying invoices.'}
          </p>
        </>
      )}
    </>
  )
}
