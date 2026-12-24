import { afterEach, expect, it } from 'vitest'
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { Attribution, BusinessInsights, ScenarioComparison } from './DecisionSupport'
import type { Explanation, Simulation } from './api'

afterEach(cleanup)

it('distinguishes points from percent and explains insufficient history', () => {
  const scope = {
    start: '2025-01-03',
    end: '2025-01-03',
    prior_start: '2025-01-02',
    prior_end: '2025-01-02',
  }
  const display = render(<BusinessInsights data={{ ...scope, comparable: false, insights: [] }} />)
  expect(screen.getByText(/shorter or later/)).toBeTruthy()
  display.rerender(
    <BusinessInsights
      data={{
        ...scope,
        comparable: true,
        insights: [
          {
            metric: 'units',
            before: 1,
            after: 2,
            change: 1,
            highlight: true,
            explanation: 'Units doubled',
          },
          {
            metric: 'retention',
            before: 0.15,
            after: 0.1,
            change: -5,
            highlight: true,
            explanation: 'Fewer returned',
          },
        ],
      }}
    />,
  )
  expect(screen.getByText('+100%')).toBeTruthy()
  expect(screen.getByText('-5 pp')).toBeTruthy()
  fireEvent.click(screen.getByText('Show details'))
  expect(screen.getByText('Fewer returned')).toBeTruthy()
  expect(screen.getByText('15.0% → 10.0%')).toBeTruthy()
  fireEvent.click(screen.getByText('Hide details'))
  expect(screen.queryByText('Fewer returned')).toBeNull()
})

const data: Explanation = {
  run_id: 'fixture',
  model: 'Random Forest',
  method: 'SHAP',
  rule: null,
  dates: ['2025-03-10', '2025-03-11'],
  predictions: [12, 7],
  base: 10,
  adjustments: [0, 0],
  drivers: [
    { feature: 'lag_1', label: 'Yesterday', inputs: [8, 12], effects: [3, 0], mean_absolute: 1.5 },
    { feature: 'lag_7', label: '7 days ago', inputs: [1, 4], effects: [-1, -3], mean_absolute: 2 },
  ],
}
it('changes the local explanation by date and ranks mean absolute effects across days', () => {
  render(<Attribution data={data} />)
  expect(screen.getAllByRole('listitem')[0].textContent).toContain('Yesterday')
  fireEvent.change(screen.getByLabelText('Forecast date'), { target: { value: '1' } })
  expect(screen.getAllByRole('listitem')[0].textContent).toContain('7 days ago')
  expect(screen.getByText(/lowered the forecast by 3/)).toBeTruthy()
  fireEvent.click(screen.getByText('Across horizon'))
  expect(screen.getAllByRole('listitem')[0].textContent).toContain('7 days ago')
  expect(screen.queryByLabelText('Forecast date')).toBeNull()
})

it('describes a baseline without inventing SHAP values', () => {
  render(
    <Attribution
      data={{
        ...data,
        method: 'Rule',
        base: null,
        model: 'Naive',
        rule: 'Repeat the last daily count.',
        drivers: [],
      }}
    />,
  )
  expect(screen.getByText(/Repeat the last daily count/)).toBeTruthy()
  expect(screen.queryByRole('list')).toBeNull()
  expect(screen.queryByText('Across horizon')).toBeNull()
})

it('compares money, risk and missing values in the what-if table', () => {
  const result = {
    baseline: { risk: 10, revenue: 100, price: null },
    scenario: { risk: 22, revenue: 65, price: null },
    simulation: [{ date: '2025-01-01' }],
    demand_factor: 0.9,
  } as Simulation
  const plan = {
    requested: 0,
    sold: 0,
    lost: 0,
    order: 0,
    lead_days: 5,
    gross_profit: null,
    holding: 0,
    ordering: 0,
    contribution: null,
  }
  render(
    <ScenarioComparison
      result={{
        ...result,
        baseline: { ...plan, ...result.baseline },
        scenario: { ...plan, ...result.scenario },
      }}
    />,
  )
  const table = screen.getByRole('table')
  expect(within(table).getByText('+12 pp')).toBeTruthy()
  expect(within(table).getByText('-£35.00')).toBeTruthy()
  expect(screen.getByText(/No sale price/)).toBeTruthy()
})
