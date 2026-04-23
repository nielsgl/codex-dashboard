import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { BrowserRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'

import App from './App'

const mockedApi = vi.hoisted(() => ({
  kpis: vi.fn(async () => ({ total_threads: 1, total_tokens: 2, estimated_cost_usd: 0.1, reported_cost_usd: 0.0, reconciled_cost_usd: 0.1 })),
  timeseries: vi.fn(async () => ({ points: [] })),
  projects: vi.fn(async () => ({ items: [] })),
  refresh: vi.fn(async () => ({ run_id: 'r1', status: 'success' })),
  projectThreads: vi.fn(async () => ({ items: [] })),
  allThreads: vi.fn(async () => ({ total: 0, limit: 25, offset: 0, items: [] })),
  threadDetail: vi.fn(async () => ({ thread: { thread_id: 't1', project_id: 'p1', project_name: 'p1', session_directory: null }, timeline: [] })),
}))

vi.mock('./api', () => ({
  API_BASE: 'http://127.0.0.1:18731',
  api: mockedApi,
}))

vi.mock('./components/LineChart', () => ({
  LineChart: () => <div>chart</div>,
}))

class MockWebSocket {
  onopen: (() => void) | null = null
  onclose: (() => void) | null = null
  onerror: (() => void) | null = null
  onmessage: ((event: { data: string }) => void) | null = null

  constructor(_: string) {
    setTimeout(() => this.onopen?.(), 0)
  }

  close() {
    this.onclose?.()
  }
}

beforeEach(() => {
  vi.clearAllMocks()
  vi.stubGlobal('WebSocket', MockWebSocket)
})

describe('App', () => {
  it('renders dashboard shell heading', async () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <BrowserRouter>
          <App />
        </BrowserRouter>
      </QueryClientProvider>,
    )
    expect(await screen.findByText('Codex Usage Console')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'All Threads' })).toBeInTheDocument()
  })

  it('refresh button triggers refresh and invalidates cached queries', async () => {
    const queryClient = new QueryClient()
    const invalidateSpy = vi.spyOn(queryClient, 'invalidateQueries')

    render(
      <QueryClientProvider client={queryClient}>
        <BrowserRouter>
          <App />
        </BrowserRouter>
      </QueryClientProvider>,
    )

    await userEvent.click(await screen.findByRole('button', { name: 'Trigger Refresh' }))

    await waitFor(() => {
      expect(mockedApi.refresh).toHaveBeenCalledTimes(1)
    })

    await waitFor(() => {
      expect(invalidateSpy).toHaveBeenCalled()
    })
  })
})
