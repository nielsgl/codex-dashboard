import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'

import { AllThreadsPage } from './AllThreadsPage'

const mockedApi = vi.hoisted(() => ({
  projects: vi.fn(async () => ({
    items: [
      {
        project_name: 'alpha',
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
            project_name: 'alpha',
            cwd_normalized: '/Users/<user>/code/alpha',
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
  allThreads: vi.fn(async () => ({
    total: 1,
    limit: 25,
    offset: 0,
    items: [
      {
        thread_id: 't-1',
        project_id: 'proj-1',
        project_name: 'alpha',
        title_redacted: 'Build dashboard',
        created_at: '2026-04-01T10:00:00Z',
        updated_at: '2026-04-02T11:00:00Z',
        tokens_total: 1200,
        chat_turn_events_total: 12,
        cost_usd: 0.34,
        cost_confidence: 'estimated',
        model: 'gpt-5.1',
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

describe('AllThreadsPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('renders rows from all-threads API', async () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter>
          <AllThreadsPage />
        </MemoryRouter>
      </QueryClientProvider>,
    )

    expect(await screen.findByText('All Threads')).toBeInTheDocument()
    expect(await screen.findByText('Build dashboard')).toBeInTheDocument()
    expect(mockedApi.allThreads).toHaveBeenCalled()
  })

  it('updates query params and refetches when project filter changes', async () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter>
          <AllThreadsPage />
        </MemoryRouter>
      </QueryClientProvider>,
    )

    await screen.findByRole('option', { name: /alpha/ })
    const projectSelect = await screen.findByLabelText('Project')
    await userEvent.selectOptions(projectSelect, 'proj-1')

    await waitFor(() => {
      expect(mockedApi.allThreads).toHaveBeenCalledWith(expect.objectContaining({ project: 'proj-1' }))
    })
  })
})
