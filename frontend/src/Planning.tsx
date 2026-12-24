import { useState } from 'react'
import { ForecastDrivers, ScenarioComparison } from './DecisionSupport'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { RefreshCw, SlidersHorizontal } from 'lucide-react'
import {
  ComposedChart,
  Line,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
  Legend,
  ReferenceLine,
} from 'recharts'
import {
  day,
  number,
  params,
  request,
  useData,
  type Product,
  type Forecast,
  type Stock,
  type Simulation,
  type Page,
  type Run,
} from './api'
import {
  Card,
  Stats,
  State,
  Table,
  Heading,
  ProductPicker,
  Pager,
  Selector,
  SearchBox,
  chartAxis,
  tip,
  Modal,
  Tabs,
} from './ui'

const percent = (v: number | null) => (v === null ? '—' : number(v, 2) + '%')
function ForecastChart({ result }: { result: Forecast }) {
  const recent = result.history.slice(-60)
  const points = [
    ...recent.map((r, i) => ({
      date: r.date,
      observed: r.units,
      predicted: i === recent.length - 1 ? r.units : null,
    })),
    ...result.forecast.map((r) => ({
      date: r.date,
      predicted: r.units,
      band: [r.lower, r.upper],
    })),
  ]
  return (
    <Card
      title="Daily demand"
      sub="Last 60 observed days and forecast · Shading uses the 80th percentile of validation absolute errors."
    >
      <div className="legend">
        <span>
          <i />
          Observed units
        </span>
        <span>
          <i className="teal" />
          Forecast
        </span>
      </div>
      <div className="chart">
        <ResponsiveContainer>
          <ComposedChart data={points} margin={{ right: 20, top: 15 }}>
            <CartesianGrid vertical={false} stroke="var(--line)" strokeDasharray="4 4" />
            <XAxis
              {...chartAxis}
              dataKey="date"
              tickFormatter={(v) => day(v, false)}
              minTickGap={24}
              tickMargin={10}
            />
            <YAxis {...chartAxis} width={67} tickFormatter={(v) => number(v)} />
            <Tooltip
              contentStyle={tip}
              labelFormatter={(v) => day(String(v))}
              formatter={(v) =>
                Array.isArray(v) ? v.map((n) => number(+n, 1)).join(' – ') : number(Number(v), 1)
              }
            />
            <ReferenceLine x={recent.at(-1)?.date} stroke="var(--muted)" strokeDasharray="4 5" />
            <Area
              name="Error band"
              dataKey="band"
              stroke="none"
              fill="#12b8a9"
              fillOpacity={0.18}
            />
            <Line
              name="Observed"
              dataKey="observed"
              dot={false}
              strokeWidth={2.2}
              stroke="#6955f4"
            />
            <Line
              name="Forecast"
              dataKey="predicted"
              dot={false}
              strokeWidth={2.2}
              stroke="#0eb4a7"
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </Card>
  )
}
const horizons = ['7 days', '30 days', '90 days'] as const
export function Demand({ products, admin }: { products: Product[]; admin: boolean }) {
  const [sku, pick] = useState(''),
    [horizon, set] = useState<(typeof horizons)[number]>('30 days')
  const product_id = sku || '__all__'
  const { data, error, refetch } = useData<Forecast>(
    '/forecast' + params({ product_id, horizon: parseInt(horizon) }),
  )
  const models = useData<{ training: string[]; runs: Run[] }>('/models')
  const cache = useQueryClient()
  const train = useMutation({
    mutationFn: () => request('/models/train' + params({ product_id }), {}),
    onSuccess: () => cache.invalidateQueries(),
  })
  const current = data?.run
  return (
    <>
      <Heading
        title="Demand forecasting"
        sub="Daily units sold · Chronological validation and testing"
      >
        <ProductPicker
          products={products}
          set={(v) => {
            train.reset()
            pick(v)
          }}
          value={sku}
        />
        <Tabs values={horizons} value={horizon} set={set} />
        {admin && (
          <button
            className="primary"
            disabled={train.isPending || data?.training}
            onClick={() => train.mutate()}
          >
            <RefreshCw className={train.isPending ? 'animate-spin' : ''} />
            {train.isPending ? 'Training…' : current ? 'Retrain' : 'Train model'}
          </button>
        )}
      </Heading>
      {train.error && (
        <p role="alert" className="error">
          {train.error.message}
        </p>
      )}
      {models.data && (
        <div className="actions">
          <span className="note">Trained series</span>
          {Array.from(new Set(models.data.runs.map((r) => r.product_id)))
            .slice(0, 12)
            .map((p) => (
              <button
                className="chip"
                aria-pressed={p === product_id}
                onClick={() => {
                  train.reset()
                  pick(p === '__all__' ? '' : p)
                }}
                key={p}
              >
                {p === '__all__' ? 'All products' : p}
              </button>
            ))}
        </div>
      )}
      {!data ? (
        <State error={error} retry={refetch} />
      ) : !current ? (
        <>
          <State
            empty={
              'No trained model for this selection. At least 77 days of history and administrator access are required to train.'
            }
          />
          {data.history.length > 0 && <ForecastChart result={data} />}
        </>
      ) : (
        <>
          <Stats
            items={[
              [
                horizon + ' · expected units',
                number(data.total),
                day(data.forecast[0].date) + ' – ' + day(data.forecast.at(-1)!.date),
              ],
              ['Selected model', current.model, current.fold_days + '-day holdout'],
              ['Test WAPE', percent(current.wape), 'Lower is better'],
              [
                'Demand drift',
                current.drift ? 'Detected' : 'No signal',
                'KS test · p = ' + number(current.p_value, 4),
              ],
            ]}
          />
          <ForecastChart result={data} />
          <ForecastDrivers
            key={current.id + horizon}
            runId={current.id}
            horizon={parseInt(horizon)}
          />
          <Card
            title="Model comparison"
            sub="Lowest validation MAE wins. Test metrics are reported after selection. WAPE is undefined when all actuals are zero."
          >
            <Table
              headers={[
                'Model',
                'Validation MAE',
                'Test MAE',
                'Test RMSE',
                'Test WAPE',
                'Parameters',
              ]}
              rows={data.evaluations.map((r) => [
                <>
                  {r.model} {r.selected && <em className="good">Selected</em>}
                </>,
                number(r.validation_mae, 2),
                number(r.mae, 2),
                number(r.rmse, 2),
                percent(r.wape),
                Object.entries(r.params)
                  .map(([k, v]) => k + ' = ' + v)
                  .join(', ') || '—',
              ])}
            />
          </Card>
          <Card title="Training history" sub={data.name + ' · Last 10 versions'}>
            <Table
              headers={['Run', 'Trained', 'Model', 'MAE', 'RMSE', 'WAPE', 'Drift']}
              rows={data.runs.map((r) => [
                <code title={r.artifact}>{r.id.slice(0, 10)}</code>,
                new Date(r.trained_at).toLocaleString(),
                r.model,
                number(r.mae, 2),
                number(r.rmse, 2),
                percent(r.wape),
                r.drift ? 'Yes' : 'No',
              ])}
            />
          </Card>
        </>
      )}
    </>
  )
}
const adjustments = [
  ['price_change_pct', 'Price change (%)', -80, 200, 0.1],
  ['demand_change_pct', 'Demand change (%)', -100, 300, 0.1],
  ['price_elasticity', 'Price sensitivity', 0, 3, 0.01],
  ['supplier_delay_days', 'Supplier delay (days)', 0, 89, 1],
] as const
const inputs = [
  ['on_hand', 'Opening stock (units)', 0, 2e9, 1],
  ['lead_time', 'Lead time (days)', 1, 90, 1],
  ['holding_cost', 'Annual holding cost (£/unit)', 0.0001, 1e7, 0.0001],
  ['order_cost', 'Order cost (£)', 0.0001, 1e7, 0.0001],
  ['service_level', 'Service level (%)', 50.01, 99.99, 0.01],
] as const
function Scenario({ stock, close }: { stock: Stock; close: () => void }) {
  const [scenario, change] = useState<Record<string, number>>({})
  const run = useMutation({
    mutationFn: (values: Record<string, number>) =>
      request<Simulation>('/inventory/simulate', {
        product_id: stock.product_id,
        ...values,
      }),
  })
  const r = run.data || stock
  return (
    <Modal title="Replenishment simulator" close={close}>
      <div>
        <b>{stock.name}</b>
        <p>
          {stock.product_id} · {stock.model} · Simulated inputs
        </p>
      </div>
      <form
        onChange={() => {
          if (!run.isIdle) run.reset()
        }}
        onReset={() => {
          run.reset()
          change({})
        }}
        onSubmit={(e) => {
          e.preventDefault()
          const form = new FormData(e.currentTarget)
          const next = Object.fromEntries(
            [...inputs, ...adjustments].map(([k]) => [
              k,
              Number(form.get(k)) / (k === 'service_level' ? 100 : 1),
            ]),
          )
          change(next)
          run.mutate(next)
        }}
      >
        <fieldset disabled={run.isPending} className="what-controls">
          <legend>What-if assumptions</legend>
          <div className="form-grid">
            {adjustments.map(([k, label, min, max, step]) => (
              <label key={k}>
                {label}
                <input
                  type="number"
                  name={k}
                  min={min}
                  max={max}
                  step={step}
                  required
                  defaultValue={0}
                />
              </label>
            ))}
          </div>
          <small>
            Demand change is independent of price. Sensitivity 0 keeps demand fixed when price
            changes. At 1, a 10% price increase divides demand by 1.10. This is an assumption. Delay
            adds to lead time, up to 90 days total.
          </small>
        </fieldset>
        <div className="form-grid">
          {inputs.map(([k, label, min, max, step]) => (
            <label key={k}>
              {label}
              <input
                type="number"
                name={k}
                min={min}
                max={max}
                step={step}
                required
                disabled={run.isPending}
                defaultValue={stock[k] * (k === 'service_level' ? 100 : 1)}
              />
            </label>
          ))}
        </div>
        <div className="actions mt-4">
          <button className="primary" disabled={run.isPending}>
            {run.isPending ? 'Simulating…' : 'Run simulation'}
          </button>
          <button type="reset" disabled={run.isPending}>
            Reset assumptions
          </button>
        </div>
      </form>
      {run.error && (
        <p role="alert" className="error">
          {run.error.message}
        </p>
      )}
      {run.data && <ScenarioComparison result={run.data} />}
      <p>
        {run.data
          ? 'Scenario · ' +
            run.data.lead_time +
            ' days lead time · ' +
            number(scenario.on_hand) +
            ' opening units'
          : 'Current simulated plan'}{' '}
        · Demand {number(r.daily_demand, 2)} units/day
      </p>
      <div className="result-grid">
        {(
          [
            ['Recommended order', r.recommended],
            ['Safety stock', r.safety_stock],
            ['Reorder point', r.reorder_point],
            ['EOQ', r.eoq],
            ['Stockout risk', percent(r.risk)],
            ['Turnover', number(r.turnover, 2)],
            ['Days of cover', number(r.coverage, 1)],
          ] as const
        ).map(([name, v]) => (
          <span key={name}>
            {name}
            <b>{v}</b>
          </span>
        ))}
      </div>
      {run.data && (
        <>
          <p>
            90-day projection · <b>{number(run.data.lost_units, 1)}</b> units unfilled with order vs{' '}
            {number(run.data.lost_without_order, 1)} without. Original recommendation{' '}
            {stock.recommended} units.
          </p>
          <div className="chart short">
            <ResponsiveContainer>
              <ComposedChart data={run.data.simulation}>
                <XAxis
                  {...chartAxis}
                  dataKey="date"
                  tickFormatter={(v) => day(v, false)}
                  minTickGap={18}
                />
                <YAxis {...chartAxis} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Tooltip contentStyle={tip} />
                <Line
                  name="Original plan"
                  dataKey="original"
                  stroke="#0eb4a7"
                  strokeDasharray="6 3"
                  dot={false}
                />
                <Line
                  name="With order"
                  dataKey="units"
                  stroke="#6955f4"
                  strokeWidth={2}
                  dot={false}
                />
                <Line
                  name="No order"
                  dataKey="without_order"
                  stroke="#eba545"
                  dot={false}
                  strokeDasharray="4 3"
                />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        </>
      )}
      <small>
        One order, received after the lead time. Lost demand is not backlogged. Scenarios leave
        inventory unchanged.
      </small>
    </Modal>
  )
}
export function Inventory() {
  const [sku, select] = useState<Stock | null>(null),
    [q, search] = useState(''),
    [page, set] = useState(1),
    [status, filter] = useState('')
  const { data, error, refetch } = useData<
    Page<Stock> & { reorder_count: number; overstock_count: number }
  >('/inventory' + params({ q, status, page, page_size: 20 }))
  return (
    <>
      <Heading
        title="Inventory management"
        sub="Simulated supply chain · Forecasts or trailing mean by product"
      >
        <SearchBox
          value={q}
          hint="Search stock"
          set={(v) => {
            search(v)
            set(1)
          }}
        />
        <Selector
          title="All statuses"
          choices={['Reorder', 'Healthy', 'Overstock']}
          value={status}
          set={(v) => {
            filter(v)
            set(1)
          }}
        />
      </Heading>
      {!data ? (
        <State error={error} retry={refetch} />
      ) : (
        <>
          <Stats
            items={[
              ['Matching products', number(data.total)],
              ['Reorder', number(data.reorder_count), 'Before status filter'],
              ['Overstock', number(data.overstock_count), 'Before status filter'],
            ]}
          />
          <Card
            title="Replenishment plan"
            sub="Simulate price changes, demand shifts and supplier delays. Each comparison uses 90 days of stock and sales estimates."
          >
            <Table
              headers={[
                'Product',
                'ABC',
                'On hand',
                'Cover',
                'Reorder at',
                'Risk',
                'Order qty',
                'Status',
                'Scenario',
              ]}
              rows={data.items.map((r) => [
                <div className="wrap">
                  {r.name}
                  <small>
                    {r.product_id} · {r.model}
                  </small>
                </div>,
                r.abc,
                number(r.on_hand),
                r.coverage == null ? '—' : number(r.coverage, 1) + 'd',
                r.reorder_point,
                percent(r.risk),
                number(r.recommended),
                <em
                  className={
                    r.status === 'Healthy' ? 'good' : r.status === 'Reorder' ? 'bad' : 'warn'
                  }
                >
                  {r.status}
                </em>,
                <button onClick={() => select(r)}>
                  <SlidersHorizontal />
                  Simulate
                </button>,
              ])}
            />
            <Pager page={page} set={set} total={data.total} />
          </Card>
        </>
      )}
      {sku && <Scenario stock={sku} close={() => select(null)} />}
    </>
  )
}
