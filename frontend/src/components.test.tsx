import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { day, params, request, type Dataset } from './api'
import { initial } from './Sales'
import { Pager, ProductPicker, State, Table, Tabs } from './ui'
import { Assistant } from './Intelligence'

afterEach(() => {
  cleanup()
  sessionStorage.clear()
  vi.unstubAllGlobals()
})
describe('date and filter behavior', () => {
  const dataset: Dataset = {
    source: 'fixture',
    kind: 'upload',
    id: 5,
    created_at: '2024-03-01T10:00:00Z',
    start_date: '2024-02-01',
    end_date: '2024-03-01',
    row_count: 3,
    metadata_json: {},
  }
  it('includes both endpoints and clamps 90 days to available history', () => {
    expect(initial(dataset).start).toBe('2024-02-01')
    expect(initial({ ...dataset, start_date: '2020-01-01' }).start).toBe('2023-12-03')
    expect(day('2024-02-29')).toBe('29 Feb 2024')
    expect(params({ q: 'A & B', size: 0, blank: '' })).toBe('?q=A+%26+B&size=0')
  })
  it('filters product names and IDs without changing case-sensitive SKU keys', () => {
    const pick = vi.fn()
    render(
      <ProductPicker
        products={[
          { id: 'b9', name: 'Lantern' },
          { id: 'A1', name: 'Notebook' },
        ]}
        value=""
        set={pick}
      />,
    )
    fireEvent.click(screen.getByText('All products'))
    fireEvent.change(screen.getByLabelText('Find product'), { target: { value: 'B9' } })
    expect(screen.queryByText('Notebook')).toBeNull()
    fireEvent.click(screen.getByText('Lantern'))
    expect(pick).toHaveBeenCalledWith('b9')
  })
  it('calls the correct page and interval callbacks', () => {
    const change = vi.fn()
    render(
      <>
        <Pager page={1} set={change} total={23} />
        <Tabs values={['Daily', 'Weekly']} value="Daily" set={change} />
      </>,
    )
    expect((screen.getByLabelText('Previous page') as HTMLButtonElement).disabled).toBe(true)
    fireEvent.click(screen.getByLabelText('Next page'))
    expect(change).toHaveBeenCalledWith(2)
    fireEvent.click(screen.getByText('Weekly'))
    expect(change).toHaveBeenCalledWith('Weekly')
  })
})
it('shows empty table, loading, and retry controls', () => {
  const retry = vi.fn()
  const view = render(<Table headers={['Revenue']} rows={[]} />)
  expect(screen.getByRole('status').textContent).toContain('No matching records')
  view.rerender(<State />)
  expect(screen.getByRole('status').textContent).toContain('Loading')
  view.rerender(<State error={new Error('Offline')} retry={retry} />)
  fireEvent.click(screen.getByRole('button'))
  expect(retry).toHaveBeenCalledOnce()
})
it('attaches the session token and requests logout on expiration', async () => {
  sessionStorage.setItem('token', 'fixture')
  const expired = vi.fn()
  window.addEventListener('logout', expired, { once: true })
  const fetcher = vi.fn(
    async (_url: string, _init: RequestInit) =>
      new Response(JSON.stringify({ detail: 'Expired' }), { status: 401 }),
  )
  vi.stubGlobal('fetch', fetcher)
  await expect(request('/sales')).rejects.toThrow('Expired')
  expect((fetcher.mock.calls[0][1].headers as Headers).get('Authorization')).toBe('Bearer fixture')
  expect(expired).toHaveBeenCalledOnce()
})
it('renders an assistant answer with its evidence and date range', async () => {
  const answer = {
    answer: 'Test answer',
    source: 'Local test',
    rows: [{ SKU: 'XY9' }],
    start: '2024-06-01',
    end: '2024-06-03',
  }
  const fetcher = vi.fn(async () => new Response(JSON.stringify(answer)))
  vi.stubGlobal('fetch', fetcher)
  render(
    <QueryClientProvider client={new QueryClient()}>
      <Assistant />
    </QueryClientProvider>,
  )
  fireEvent.click(screen.getByText(/highest revenue/))
  await waitFor(() => expect(screen.getByText('Test answer')).toBeTruthy())
  expect(screen.getByText('XY9')).toBeTruthy()
  expect(screen.getByText(/Local test/).textContent).toContain('3 Jun 2024')
  fireEvent.click(screen.getByText('Clear history'))
  expect(screen.queryByText('Test answer')).toBeNull()
})
