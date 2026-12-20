import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import {
  BarChart3,
  Database,
  FlaskConical,
  Package,
  Users,
  ChartNoAxesCombined,
  ArrowUpFromLine,
  FileSpreadsheet,
} from 'lucide-react'
import { type Dataset, type User, useData, day, number, request, go } from './api'
import { Heading, Table, Card, Stats, State, Export, Modal, Tabs } from './ui'

const reports = [
  [
    'sales',
    'Sales performance',
    'Daily orders, revenue, units, credits and estimated profit using simulated costs.',
    BarChart3,
  ],
  [
    'inventory',
    'Inventory plan',
    'Simulated supply inputs, service levels, risk and replenishment by SKU.',
    Package,
  ],
  ['customers', 'Customer segments', 'Customer ID, RFM profiles and cluster assignments.', Users],
  [
    'forecast',
    'Demand forecast',
    '90 daily estimates and empirical bands for each trained series.',
    ChartNoAxesCombined,
  ],
  [
    'evaluation',
    'Model evaluation',
    'Validation and test errors by model for the latest runs.',
    FlaskConical,
  ],
] as const
export function Reports() {
  return (
    <>
      <Heading
        title="Reports"
        sub="Full active dataset · For date, country or product filters, export from Sales analytics."
      />
      <div className="stack">
        {reports.map(([id, title, copy, Icon]) => (
          <section className="card report" key={id}>
            <i>
              <Icon />
            </i>
            <div>
              <h2>{title}</h2>
              <p>{copy}</p>
            </div>
            <div className="actions">
              {['csv', 'xlsx', 'pdf'].map((fmt) => (
                <Export key={fmt} format={fmt} report={id} />
              ))}
            </div>
          </section>
        ))}
      </div>
      <p className="note">
        PDFs summarize key columns. CSV and Excel include full fields. A forecast or evaluation
        report requires a trained series.
      </p>
    </>
  )
}

export function Datasets({ admin }: { admin: boolean }) {
  const { data, error, refetch } = useData<Dataset[]>('/datasets')
  const [file, select] = useState<File>(),
    [pending, choose] = useState('')
  const cache = useQueryClient()
  const load = useMutation({
    mutationFn: async (source: string) => {
      const body = new FormData()
      if (file) body.append('file', file)
      return request<Dataset>('/datasets/' + source, source === 'upload' ? body : {})
    },
    onSuccess: async () => {
      cache.removeQueries({ type: 'inactive' })
      await cache.invalidateQueries()
      go('overview')
    },
  })
  const cur = data?.[0],
    meta = cur?.metadata_json
  return (
    <>
      <Heading
        title="Dataset management"
        sub="One active snapshot · Historical import metadata is retained."
      />
      {cur && meta && (
        <>
          <Stats
            items={[
              ['Clean lines', number(cur.row_count), cur.source],
              ['Sale lines', number(+meta.sales)],
              ['Cancellations', number(+meta.cancellations)],
              ['Returns', number(+meta.returns)],
            ]}
          />
          <div className="notice">
            Input {number(+meta.raw_rows)} rows · Invalid {number(+meta.invalid_rows)} · Duplicate{' '}
            {number(+meta.duplicate_rows)} · Non-merchandise{' '}
            {number(+meta.non_merchandise_rows || 0)} · Retained anonymous lines{' '}
            {number(+meta.anonymous_rows)}
          </div>
        </>
      )}
      {admin ? (
        <Card
          title="Import transactions"
          sub="Columns: InvoiceNo, StockCode, Description, Quantity, InvoiceDate, UnitPrice, CustomerID and Country. Use GBP and local invoice times."
        >
          <div className="stack pad">
            <div className="actions">
              <button onClick={() => choose('uci')} disabled={load.isPending}>
                <Database />
                Load UCI Online Retail
              </button>
              <button onClick={() => choose('demo')} disabled={load.isPending}>
                <FlaskConical />
                Load simulated demo
              </button>
            </div>
            <form
              className="actions"
              onSubmit={(e) => {
                e.preventDefault()
                choose('upload')
              }}
            >
              <input
                aria-label="Transaction file"
                type="file"
                accept=".csv,.xlsx"
                required
                onChange={(e) => select(e.target.files?.[0])}
              />
              <button className="primary" disabled={!file || load.isPending}>
                <ArrowUpFromLine />
                Upload
              </button>
            </form>
            <small>
              CSV or XLSX · Up to 80 MiB and 600,000 rows. UCI uses a verified download or the
              cached official workbook.
            </small>
            {load.isPending && (
              <p role="status">
                Cleaning, loading and training. This may take a few minutes. Keep this page open.
              </p>
            )}
            {load.error && (
              <p role="alert" className="error">
                {load.error.message}
              </p>
            )}
          </div>
        </Card>
      ) : (
        <div className="notice">Only an administrator can replace the dataset.</div>
      )}
      <Card title="Import history">
        {!data ? (
          <State error={error} retry={refetch} />
        ) : (
          <Table
            headers={['Source', 'Imported', 'Type', 'First date', 'Last date', 'Lines', 'Snapshot']}
            rows={data.map((ds, i) => [
              ds.source,
              new Date(ds.created_at).toLocaleString(),
              ds.kind,
              day(ds.start_date),
              day(ds.end_date),
              number(ds.row_count),
              i === 0 ? <em className="good">Active</em> : 'Metadata only',
            ])}
          />
        )}
      </Card>
      <div className="notice">
        <FileSpreadsheet /> UCI sales are historical observations. Demo transactions, stock,
        suppliers, lead times and costs are simulated. Forecasts, alerts and customer segments are
        derived.
      </div>
      {pending && (
        <Modal title="Replace the active dataset?" close={() => choose('')}>
          <p>
            Import{' '}
            {pending === 'upload'
              ? file?.name
              : pending === 'demo'
                ? 'simulated transactions'
                : 'UCI Online Retail'}{' '}
            and replace the current sales, inventory, segments, alerts and model history. This
            cannot be undone. A failed import keeps your current data.
          </p>
          <div className="actions">
            <button onClick={() => choose('')}>Cancel</button>
            <button
              className="primary"
              onClick={() => {
                load.mutate(pending)
                choose('')
              }}
            >
              Replace and train
            </button>
          </div>
        </Modal>
      )}
    </>
  )
}
export function Settings({
  user,
  dark,
  toggle,
  logout,
}: {
  user: User
  dark: boolean
  toggle: () => void
  logout: () => void
}) {
  return (
    <>
      <Heading title="Settings" sub="Manage your session and local display preferences." />
      <Card title="Account">
        <div className="pad stack">
          <p>
            {user.email} · {user.role}
          </p>
          <p>
            {user.role === 'admin'
              ? 'Can import data and train models.'
              : 'Read, export, simulate and acknowledge alerts.'}
          </p>
          <div>
            <button onClick={logout}>Sign out</button>
          </div>
        </div>
      </Card>
      <Card title="Appearance">
        <div className="pad">
          <Tabs
            values={['Light', 'Dark']}
            value={dark ? 'Dark' : 'Light'}
            set={(v) => {
              if ((v === 'Dark') !== dark) toggle()
            }}
          />
        </div>
      </Card>
      <Card title="Data conventions">
        <div className="pad stack">
          <p>
            Currency is GBP. Dates use the dataset calendar. The initial overview shows up to 90
            days ending on the last invoice.
          </p>
          <p>
            Inventory is simulated in every dataset. Estimated gross profit uses simulated unit
            costs before returns, taxes and overhead.
          </p>
          <a className="link" href="/api/openapi.json" target="_blank" rel="noreferrer">
            Open API schema
          </a>
        </div>
      </Card>
    </>
  )
}
