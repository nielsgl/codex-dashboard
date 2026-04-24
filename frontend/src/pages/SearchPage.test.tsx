import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'

import { SearchPage } from './SearchPage'

const mockedApi = vi.hoisted(() => ({
  projects: vi.fn(async () => ({
    total: 1,
    limit: 50,
    offset: 0,
    items: [
      {
        project_name: 'symphony',
        tokens_total: 0,
        log_events_total: 0,
        chat_turn_events_total: 0,
        estimated_cost_usd: 0,
        reported_cost_usd: 0,
        threads_active: 0,
        error_rate: 0,
        worktrees: [
          {
            project_id: 'proj-1',
            project_name: 'symphony',
            cwd_normalized: '/Users/<user>/code/symphony',
            tokens_total: 0,
            log_events_total: 0,
            chat_turn_events_total: 0,
            estimated_cost_usd: 0,
            reported_cost_usd: 0,
            threads_active: 0,
            error_rate: 0,
          },
        ],
      },
    ],
  })),
  searchMessages: vi.fn(async () => ({
    total: 1,
    limit: 50,
    offset: 0,
    items: [
      {
        thread_id: 't-1',
        project_id: 'proj-1',
        project_name: 'symphony',
        session_directory: '/Users/<user>/code/symphony',
        message_timestamp: '2026-04-14T10:00:00Z',
        role: 'assistant',
        snippet: 'Implement workflow diagnostics now',
        match_ranges: [{ start: 10, end: 18 }],
        score: 0.87,
      },
    ],
  })),
}))

vi.mock('../api', () => ({
  api: mockedApi,
}))

vi.mock('../state/silentThreads', () => ({
  useSilentThreads: () => ({ includeSilent: true, setIncludeSilent: vi.fn() }),
}))

describe('SearchPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('calls search endpoint when q is present and renders results', async () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter initialEntries={['/search?q=workflow']}>
          <SearchPage />
        </MemoryRouter>
      </QueryClientProvider>,
    )

    expect(await screen.findByText('Conversation Search')).toBeInTheDocument()
    expect(await screen.findByText('Implement workflow diagnostics now')).toBeInTheDocument()
    expect(mockedApi.searchMessages).toHaveBeenCalledWith(expect.objectContaining({ q: 'workflow' }))
  })

  it('updates role filter and refetches', async () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter initialEntries={['/search?q=workflow']}>
          <SearchPage />
        </MemoryRouter>
      </QueryClientProvider>,
    )

    const roleSelect = await screen.findByLabelText('Role')
    await userEvent.selectOptions(roleSelect, 'user')

    await waitFor(() => {
      expect(mockedApi.searchMessages).toHaveBeenCalledWith(expect.objectContaining({ role: 'user' }))
    })
  })

  it('shows min-score hint when no matches and threshold is high', async () => {
    mockedApi.searchMessages.mockResolvedValueOnce({
      total: 0,
      limit: 50,
      offset: 0,
      items: [],
    })

    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter initialEntries={['/search?q=elicit&min_score=0.8']}>
          <SearchPage />
        </MemoryRouter>
      </QueryClientProvider>,
    )

    expect(await screen.findByText('No matches found for this query/filter set.')).toBeInTheDocument()
    expect(await screen.findByText(/Try lowering Min Score/i)).toBeInTheDocument()
  })
})
