import { useState } from 'react'
import { ChevronDown, Sparkles } from 'lucide-react'
import {
  day,
  money,
  number,
  params,
  pct,
  useData,
  type BusinessInsight,
  type Explanation,
  type Plan,
  type Sales,
  type Simulation,
} from './api'
import { Card, State, Table, Tabs } from './ui'

const signed = (n: number, decimals = 2) => (n > 0 ? '+' : '') + number(n, decimals)
const titles = {
  revenue: 'Revenue',
  units: 'Units sold',
  repeat: 'Repeat buyers',
  retention: 'Retention',
}
function formatChange(i: BusinessInsight) {
  if (i.change === null) return 'No comparison'
  if (i.metric === 'repeat' || i.metric === 'retention') return signed(i.change, 1) + ' pp'
  return signed(i.change * 100, 1) + '%'
}
function figures(i: BusinessInsight, value: number | null) {
  if (value === null) return '—'
  if (i.metric === 'revenue') return money(value, 2)
  return i.metric === 'units' ? number(value) : pct(value)
}
export function BusinessInsights({
  data,
}: {
  data: Pick<Sales, 'insights' | 'comparable' | 'prior_start' | 'prior_end' | 'start' | 'end'>
}) {
  const [open, setOpen] = useState(false)
  const insights = data.insights
  if (!insights)
    return <p className="note">Restart RetailIQ to load business insights from the updated API.</p>
  const lead = insights.find((i) => i.highlight) || insights[0]
  if (!lead)
    return (
      <div className="insight-strip card">
        <div className="insight-top">
          <h2>
            <Sparkles />
            Business insights
          </h2>
          <p>
            {data.comparable
              ? 'No sales in either period for these filters.'
              : 'Choose a shorter or later range to compare two complete periods.'}
          </p>
        </div>
      </div>
    )
  return (
    <section className="insight-strip card" aria-label="Business insights">
      <div className="insight-top">
        <h2>
          <Sparkles />
          Business insights
        </h2>
        <div className="signals">
          {insights.map((i) => (
            <span key={i.metric}>
              {titles[i.metric]}{' '}
              <b className={i.highlight ? (i.change! > 0 ? 'rise' : 'fall') : ''}>
                {formatChange(i)}
              </b>
            </span>
          ))}
        </div>
        <button className="link" aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? 'Hide details' : 'Show details'} <ChevronDown />
        </button>
      </div>
      {!open ? (
        <p className="insight-lead">
          <b>{titles[lead.metric]}</b> · {lead.explanation}
        </p>
      ) : (
        <div className="insight-body">
          <p>
            {day(data.prior_start)} – {day(data.prior_end)} compared with {day(data.start)} –{' '}
            {day(data.end)} · Current filters apply to every period.
          </p>
          <div className="insight-grid">
            {insights.map((i) => (
              <div key={i.metric}>
                <div className="insight-name">
                  <b>{titles[i.metric]}</b>
                  {i.highlight && (
                    <em className={i.change! > 0 ? 'good' : 'bad'}>{formatChange(i)}</em>
                  )}
                </div>
                <strong>
                  {figures(i, i.before)} → {figures(i, i.after)}
                </strong>
                <p>{i.explanation}</p>
              </div>
            ))}
          </div>
          <small>
            Highlights flag changes of at least 10% in sales or 5 percentage points (pp) in buyer
            rates. These are descriptive thresholds. Units sold measure fulfilled demand. Comparing
            retention rates takes three complete periods of identified buyers.
          </small>
        </div>
      )}
    </section>
  )
}

const views = ['By day', 'Across horizon'] as const
export function ForecastDrivers({ runId, horizon }: { runId: string; horizon: number }) {
  const { data, error, refetch } = useData<Explanation>(
    '/forecast/explanation' + params({ run_id: runId, horizon }),
  )
  return (
    <Card
      title="Forecast drivers"
      sub={
        data
          ? data.model +
            ' · ' +
            (data.method === 'SHAP' ? 'SHAP contributions in units' : 'Baseline calculation')
          : 'Checking this model version…'
      }
    >
      {data ? <Attribution data={data} /> : <State error={error} retry={refetch} />}
    </Card>
  )
}

export function Attribution({ data }: { data: Explanation }) {
  const [index, select] = useState(0)
  const [all, expand] = useState(false)
  const [view, choose] = useState<(typeof views)[number]>('By day')
  const local = view === 'By day'
  const series = data.drivers
    .map((d) => ({ ...d, value: local ? d.effects[index] : d.mean_absolute }))
    .sort((a, b) => Math.abs(b.value) - Math.abs(a.value))
  const max = Math.abs(series[0]?.value || 1)
  const adjustment = data.adjustments[index]
  const impact = series.reduce((total, d) => total + d.value, 0)
  const top = series[0]
  const picker = (
    <select aria-label="Forecast date" value={index} onChange={(e) => select(+e.target.value)}>
      {data.dates.map((v, i) => (
        <option key={v} value={i}>
          Day {i + 1} · {day(v)}
        </option>
      ))}
    </select>
  )
  if (data.method === 'Rule')
    return (
      <div className="pad explain">
        <div className="actions">
          {picker}
          <strong>{number(data.predictions[index], 2)} units</strong>
        </div>
        <p>
          {data.rule} Future steps use earlier predictions as needed. This baseline has no tree
          features to attribute.
        </p>
      </div>
    )
  return (
    <div className="pad explain">
      <div className="actions">
        <Tabs values={views} value={view} set={choose} />
        {local ? (
          picker
        ) : (
          <p>
            {day(data.dates[0])} – {day(data.dates.at(-1)!)}
          </p>
        )}
      </div>
      {local ? (
        <div className="equation" aria-label="Prediction calculation">
          <span>
            Model average<b>{number(data.base, 2)}</b>
          </span>
          <span>
            Net feature effect<b>{signed(impact)}</b>
          </span>
          {adjustment > 0 && (
            <span>
              Zero floor<b>{signed(adjustment)}</b>
            </span>
          )}
          <span>
            Predicted units<b>{number(data.predictions[index], 2)}</b>
          </span>
        </div>
      ) : (
        <p>
          Mean absolute SHAP values across {data.dates.length} forecast days show the typical size
          of each effect, regardless of direction.
        </p>
      )}
      <p>
        {top && top.value !== 0 ? (
          <>
            <b>{top.label}</b>{' '}
            {local
              ? (top.value > 0 ? 'raised' : 'lowered') +
                ' the forecast by ' +
                number(Math.abs(top.value), 2) +
                ' units relative to the model average.'
              : 'had the largest average effect.'}
          </>
        ) : (
          'The model has no non-zero feature effects here.'
        )}
      </p>
      <div className="effects" role="list" aria-label="Feature contributions">
        {series.slice(0, all ? series.length : 5).map((d) => {
          const width = (Math.abs(d.value) / max) * (local ? 50 : 100)
          return (
            <div role="listitem" key={d.feature}>
              <span>
                {d.label}
                {local && <small>Input {number(d.inputs[index], 3)}</small>}
              </span>
              <div className={'effect-bar' + (local ? ' diverging' : '')} aria-hidden="true">
                <i
                  style={{
                    left: (local ? (d.value < 0 ? 50 - width : 50) : 0) + '%',
                    width: width + '%',
                    background: !local
                      ? 'var(--accent)'
                      : d.value < 0
                        ? 'var(--negative)'
                        : 'var(--positive)',
                  }}
                />
              </div>
              <b>{local ? signed(d.value) : number(d.value, 2)}</b>
            </div>
          )
        })}
      </div>
      {series.length > 5 && (
        <button className="link" aria-expanded={all} onClick={() => expand(!all)}>
          {all ? 'Show top 5' : 'Show all ' + series.length + ' features'} <ChevronDown />
        </button>
      )}
      <small>
        SHAP explains the model's prediction, without establishing cause. Later days use earlier
        predictions in their input history. Figures are rounded for display.
      </small>
    </div>
  )
}

const comparisonRows: [keyof Plan, string, 'cash' | 'rate' | 'units' | 'price'][] = [
  ['price', 'Selling price', 'price'],
  ['lead_days', 'Lead time (days)', 'units'],
  ['requested', 'Demand', 'units'],
  ['sold', 'Units sold', 'units'],
  ['lost', 'Units unfilled', 'units'],
  ['risk', 'Lead-time risk', 'rate'],
  ['order', 'Order quantity', 'units'],
  ['revenue', 'Revenue', 'cash'],
  ['gross_profit', 'Gross profit', 'cash'],
  ['ordering', 'Order cost', 'cash'],
  ['holding', 'Holding cost', 'cash'],
  ['contribution', 'Contribution', 'cash'],
]
export function ScenarioComparison({ result: r }: { result: Simulation }) {
  const before = r.baseline,
    after = r.scenario
  return (
    <section className="what-if" aria-label="What-if comparison" aria-live="polite">
      <h2>What-if comparison</h2>
      <p>
        {day(r.simulation[0].date)} – {day(r.simulation.at(-1)!.date)} · Demand ×
        {number(r.demand_factor, 3)} · Simulated costs and stock
      </p>
      <Table
        headers={['90 days', 'Original', 'Scenario', 'Change']}
        rows={comparisonRows.map(([field, label, unit]) => {
          const a = before[field],
            b = after[field]
          const format = (v: number | null, delta = false) =>
            v === null
              ? '—'
              : (delta && v > 0 ? '+' : '') +
                (unit === 'price'
                  ? money(v, 4)
                  : unit === 'cash'
                    ? money(v, 2)
                    : unit === 'rate'
                      ? number(v, 2) + (delta ? ' pp' : '%')
                      : number(v, 2))
          return [
            label,
            format(a),
            format(b),
            format(a === null || b === null ? null : b - a, true),
          ]
        })}
      />
      <small>
        {before.price === null
          ? 'No sale price is available. Price effects and financial estimates are omitted. '
          : 'Selling price uses the historical unit-weighted average. '}
        Gross profit deducts simulated cost of units sold. Contribution also deducts one order fee
        if placed and daily holding costs. Excludes overhead, tax and returns.
      </small>
    </section>
  )
}
