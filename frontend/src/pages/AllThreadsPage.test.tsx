import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'

import { AllThreadsPage } from './AllThreadsPage'

const mockedApi = vi.hoisted(() => ({
  projects: vi.fn(async () => ({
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
          {
            project_id: 'proj-2',
            project_name: 'symphony',
            cwd_normalized: '/Users/<user>/.codex/worktrees/feature-123/symphony',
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
        project_id: 'proj-2',
        project_name: 'symphony',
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

    await screen.findByRole('option', { name: 'symphony' })
    const projectSelect = await screen.findByLabelText('Project')
    await userEvent.selectOptions(projectSelect, 'symphony')

    await waitFor(() => {
      expect(mockedApi.allThreads).toHaveBeenCalledWith(expect.objectContaining({ project_name: 'symphony', project: undefined }))
    })
  })

  it('uses worktree filter when selected', async () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter>
          <AllThreadsPage />
        </MemoryRouter>
      </QueryClientProvider>,
    )

    await screen.findByRole('option', { name: /wt-feature-123 \(proj-2\)/ })
    const worktreeSelect = await screen.findByLabelText('Worktree')
    await userEvent.selectOptions(worktreeSelect, 'proj-2')

    await waitFor(() => {
      expect(mockedApi.allThreads).toHaveBeenCalledWith(expect.objectContaining({ project: 'proj-2' }))
    })
  })

  it('when both params are present, request uses project id filter only', async () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter initialEntries={['/threads?project=proj-2&project_name=symphony']}>
          <AllThreadsPage />
        </MemoryRouter>
      </QueryClientProvider>,
    )

    await waitFor(() => {
      expect(mockedApi.allThreads).toHaveBeenCalledWith(expect.objectContaining({
        project: 'proj-2',
        project_name: undefined,
      }))
    })
  })

  it('renders separate project, worktree, and type columns', async () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter>
          <AllThreadsPage />
        </MemoryRouter>
      </QueryClientProvider>,
    )

    expect(await screen.findByRole('columnheader', { name: 'Project' })).toBeInTheDocument()
    expect(await screen.findByRole('columnheader', { name: 'Worktree' })).toBeInTheDocument()
    expect(await screen.findByRole('columnheader', { name: 'Type' })).toBeInTheDocument()

    const projectLinks = await screen.findAllByRole('link', { name: 'symphony' })
    expect(projectLinks.length).toBeGreaterThan(0)
    expect(await screen.findByText('wt-feature-123')).toBeInTheDocument()
    expect(await screen.findByText('worktree')).toBeInTheDocument()
  })
})
