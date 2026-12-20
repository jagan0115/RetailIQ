import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { ArrowRight, Check, Send, Sparkles } from 'lucide-react'
import {
  money,
  day,
  number,
  pct,
  params,
  request,
  useData,
  type Answer,
  type Alerts,
  type Customers,
  type Page,
  type Rule,
} from './api'
import {
  Heading,
  Table,
  SearchBox,
  Selector,
  State,
  Stats,
  Card,
  Pager,
  tip,
  chartAxis,
} from './ui'

export function People() {
  const [q, search] = useState(''),
    [page, set] = useState(1),
    [segment, filter] = useState('')
  const { data, error, refetch } = useData<Customers>('/customers' + params({ q, page, segment }))
  return (
    <>
      <Heading
        title="Customer intelligence"
        sub="RFM clusters and purchase patterns for identified buyers."
      >
        <SearchBox
          value={q}
          hint="Customer ID or segment"
          set={(v) => {
            search(v)
            set(1)
          }}
        />
        <Selector
          title="All segments"
          choices={data?.segments.map((r) => r.name) || [segment]}
          value={segment}
          set={(v) => {
            filter(v)
            set(1)
          }}
        />
      </Heading>
      {!data ? (
        <State error={error} retry={refetch} />
      ) : !data.total ? (
        <State empty="This dataset has no identified buyers." />
      ) : (
        <>
          <Stats
            items={[
              ['Buyers', number(data.total)],
              ['Repeat purchase rate', pct(data.repeat_rate)],
              ['Mean spend', money(data.avg_spend, 2)],
              ['K-Means clusters', data.k, 'Silhouette ' + number(data.silhouette, 4)],
            ]}
          />
          <div className="split">
            <Card
              title="Segment profiles"
              sub="Number of buyers, mean days since last order, order frequency and spend"
            >
              <Table
                headers={['Segment', 'Buyers', 'Recency', 'Orders', 'Spend']}
                rows={data.segments.map((s) => [
                  <button
                    className="link"
                    onClick={() => {
                      filter(s.name)
                      set(1)
                    }}
                  >
                    {s.name}
                  </button>,
                  number(s.count),
                  number(s.recency, 1) + 'd',
                  number(s.frequency, 1),
                  money(s.monetary, 2),
                ])}
              />
            </Card>
            <Card
              title="Elbow analysis"
              sub={'Inertia by cluster count · Elbow ' + (data.elbow_k ?? 'unavailable')}
            >
              {data.elbow.length ? (
                <div className="chart short">
                  <ResponsiveContainer>
                    <LineChart data={data.elbow}>
                      <CartesianGrid vertical={false} stroke="var(--line)" />
                      <XAxis dataKey="k" {...chartAxis} />
                      <YAxis {...chartAxis} />
                      <Tooltip contentStyle={tip} />
                      <Line dataKey="inertia" stroke="#6955f4" strokeWidth={2.5} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <State empty="Insufficient variation for multiple clusters." />
              )}
            </Card>
          </div>
          <Card title="Buyer directory" sub="Search and segment filters apply to this table.">
            <Table
              headers={['Customer ID', 'Segment', 'Last purchase', 'Orders', 'Total spend']}
              rows={data.items.map((c) => [
                c.customer_id,
                <em className={['At risk', 'Inactive'].includes(c.segment) ? 'warn' : 'good'}>
                  {c.segment}
                </em>,
                c.recency + ' days ago',
                c.frequency,
                money(c.monetary, 2),
              ])}
            />
            <Pager page={page} set={set} total={data.matched} />
          </Card>
          <Card
            title="Monthly cohort retention"
            sub="Share of each first-purchase cohort buying again in month M+n. Dashes indicate unobserved months."
            cls="cohorts"
          >
            <Table
              headers={['Joined', 'Size', ...(data.cohorts[0]?.rates.map((_, i) => 'M' + i) || [])]}
              rows={data.cohorts.map((c) => [
                c.month,
                c.size,
                ...c.rates.map((v) => (
                  <span
                    className="retention"
                    style={{ background: 'rgba(109,88,230,' + (v || 0) * 0.46 + ')' }}
                  >
                    {pct(v, 0)}
                  </span>
                )),
              ])}
            />
          </Card>
        </>
      )}
    </>
  )
}
type Basket = Page<Rule> & {
  orders: number
  products: number
  eligible_products: number
  min_count: number
  product_cap_applied: boolean
}
export function Baskets() {
  const [q, search] = useState(''),
    [page, set] = useState(1),
    [support, sup] = useState('0.5'),
    [confidence, conf] = useState('10'),
    [lift, min] = useState('1')
  const { data, error, refetch } = useData<Basket>(
    '/basket' +
      params({
        q,
        page,
        min_support: +support / 100,
        min_confidence: +confidence / 100,
        min_lift: +lift,
      }),
  )
  return (
    <>
      <Heading
        title="Market basket analysis"
        sub="Apriori pairs · Offer the second product to buyers of the first."
      >
        <SearchBox
          value={q}
          hint="Product or SKU"
          set={(v) => {
            search(v)
            set(1)
          }}
        />
      </Heading>
      <div className="card filter-row">
        {(
          [
            ['Min. support (%)', support, sup, [0.1, 0.25, 0.5, 1, 2, 5]],
            ['Min. confidence (%)', confidence, conf, [0, 10, 20, 40, 60, 80]],
            ['Min. lift', lift, min, [0, 1, 1.5, 2, 5, 10]],
          ] as const
        ).map(([title, value, update, choices]) => (
          <label key={title}>
            {title}
            <select
              value={value}
              onChange={(e) => {
                update(e.target.value)
                set(1)
              }}
            >
              {choices.map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
          </label>
        ))}
      </div>
      {!data ? (
        <State error={error} retry={refetch} />
      ) : (
        <>
          <Stats
            items={[
              ['Orders analysed', number(data.orders)],
              [
                'Eligible products',
                number(data.eligible_products),
                'Of ' + number(data.products) + ' products',
              ],
              ['Matching rules', number(data.total)],
            ]}
          />
          <Card
            title="Cross-sell opportunities"
            sub={
              'Ranked by lift · Stored pairs must occur in at least ' +
              number(data.min_count) +
              ' baskets.' +
              (data.product_cap_applied ? ' Product cap applied.' : '')
            }
          >
            <Table
              headers={['If purchased', 'Suggest', 'Together', 'Support', 'Confidence', 'Lift']}
              rows={data.items.map((r) => [
                <div className="wrap">{r.antecedent}</div>,
                <div className="wrap">{r.consequent}</div>,
                r.pair_count,
                pct(r.support, 2),
                pct(r.confidence),
                <em className={r.lift > 1 ? 'good' : 'warn'}>{number(r.lift, 2)}×</em>,
              ])}
              empty="No pairs meet these thresholds. Lower the filters or try a different item."
            />
            <Pager page={page} set={set} total={data.total} />
          </Card>
          <p className="note">
            Support is the share of all baskets containing both items. Confidence is the share of
            first-item baskets that also contain the second. Lift above 1 means the pairing occurred
            more frequently than independence predicts.
          </p>
        </>
      )}
    </>
  )
}
export function Review() {
  const [q, search] = useState(''),
    [page, set] = useState(1),
    [status, filter] = useState(''),
    [severity, rank] = useState(''),
    [kind, type] = useState('')
  const cache = useQueryClient()
  const { data, error, refetch } = useData<Alerts>(
    '/alerts' + params({ q, status, kind, severity, page }),
  )
  const ack = useMutation({
    mutationFn: (id: number) => request('/alerts/' + id + '/acknowledge', {}),
    onSuccess: () => {
      if (status === 'open' && data?.items.length === 1 && page > 1) set(page - 1)
      return cache.invalidateQueries({
        predicate: (v) => String(v.queryKey[0]).startsWith('/alerts'),
      })
    },
  })
  return (
    <>
      <Heading
        title="Anomaly detection"
        sub="Statistical and Isolation Forest signals for review. These are not confirmed fraud."
      >
        <SearchBox
          hint="Search alerts"
          value={q}
          set={(v) => {
            search(v)
            set(1)
          }}
        />
      </Heading>
      <div className="actions">
        <Selector
          title="All types"
          choices={data?.kinds || [kind]}
          value={kind}
          set={(v) => {
            type(v)
            set(1)
          }}
        />
        <Selector
          title="All severities"
          choices={['high', 'medium', 'low']}
          value={severity}
          set={(v) => {
            rank(v)
            set(1)
          }}
        />
        <Selector
          title="All statuses"
          choices={['open', 'acknowledged']}
          value={status}
          set={(v) => {
            filter(v)
            set(1)
          }}
        />
      </div>
      {ack.error && <p className="error">{ack.error.message}</p>}
      {!data ? (
        <State error={error} retry={refetch} />
      ) : (
        <>
          <Stats
            items={[
              ['All open alerts', number(data.open)],
              ['Open high severity', number(data.high)],
              ['Matching alerts', number(data.total)],
            ]}
          />
          <Card
            title="Review queue"
            sub="Inventory alerts use simulated stock. Acknowledgement records your user ID and review time."
          >
            <Table
              headers={['Date', 'Signal', 'Reason', 'Score', 'Severity', 'Review']}
              rows={data.items.map((a) => [
                day(a.date),
                <div className="wrap">
                  {a.kind}
                  <small>{a.subject}</small>
                </div>,
                <div className="reason">{a.reason}</div>,
                number(a.score, 3),
                <em
                  className={
                    a.severity === 'high' ? 'bad' : a.severity === 'medium' ? 'warn' : 'good'
                  }
                >
                  {a.severity}
                </em>,
                a.acknowledged ? (
                  <em className="good">
                    <Check />
                    Reviewed
                  </em>
                ) : (
                  <button disabled={ack.isPending} onClick={() => ack.mutate(a.id)}>
                    Acknowledge
                  </button>
                ),
              ])}
            />
            <Pager page={page} set={set} total={data.total} />
          </Card>
        </>
      )}
    </>
  )
}

const suggestions = [
  'Which products generated the highest revenue this month?',
  'What is the expected demand next month?',
  'Which products need replenishment?',
  'Which customers are at risk of becoming inactive?',
  'Why have sales decreased?',
  'Which products are frequently purchased together?',
]
export function Assistant() {
  const [q, edit] = useState(''),
    [history, set] = useState<{ question: string; a: Answer }[]>([])
  const ask = useMutation({
    mutationFn: (question: string) => request<Answer>('/assistant', { question }),
    onSuccess: (a, question) => {
      set((h) => [{ question, a }, ...h])
      edit('')
    },
  })
  return (
    <>
      <Heading
        title="AI business assistant"
        sub="Local intent matching · Answers use the last available dataset date, not today's date."
      >
        {!!history.length && <button onClick={() => set([])}>Clear history</button>}
      </Heading>
      <div className="card chat">
        <div className="chat-brand">
          <Sparkles /> Ask RetailIQ
        </div>
        <form
          onSubmit={(e) => {
            e.preventDefault()
            if (q.trim()) ask.mutate(q.trim())
          }}
        >
          <input
            aria-label="Business question"
            placeholder="Ask about sales, stock, demand or customers…"
            value={q}
            maxLength={400}
            onChange={(e) => edit(e.target.value)}
            disabled={ask.isPending}
          />
          <button
            className="primary"
            aria-label="Send question"
            disabled={!q.trim() || ask.isPending}
          >
            <Send />
          </button>
        </form>
        {!history.length && (
          <div className="suggestions">
            {suggestions.map((s) => (
              <button
                key={s}
                disabled={ask.isPending}
                onClick={() => {
                  edit(s)
                  ask.mutate(s)
                }}
              >
                {s}
                <ArrowRight />
              </button>
            ))}
          </div>
        )}
      </div>
      {ask.isPending && <State />}
      {ask.error && <p className="error">{ask.error.message}</p>}
      <div className="stack" aria-live="polite">
        {history.map(({ question, a }, i) => (
          <Card key={i} title={question} sub={a.source + ' · ' + day(a.start) + ' – ' + day(a.end)}>
            <p className="answer">{a.answer}</p>
            {a.rows.length > 0 && (
              <Table headers={Object.keys(a.rows[0])} rows={a.rows.map((r) => Object.values(r))} />
            )}
          </Card>
        ))}
      </div>
    </>
  )
}
