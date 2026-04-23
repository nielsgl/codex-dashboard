import type {
  AllThreadsResponse,
  Kpis,
  ModelTimelineItem,
  PaginatedProjectsResponse,
  PaginatedThreadItemsResponse,
  PricingCostDiagnostics,
  SearchMessagesResponse,
  PricingSnapshot,
  PricingSnapshotDetail,
  ProjectWorktreeSeries,
  ThreadDetail,
  TimeseriesPoint,
} from './types'

export const API_BASE = import.meta.env.VITE_API_BASE_URL ?? 'http://127.0.0.1:18731'

function toQuery(params: Record<string, string | number | boolean | undefined>) {
  const sp = new URLSearchParams()
  Object.entries(params).forEach(([k, v]) => {
    if (v === undefined) return
    sp.append(k, String(v))
  })
  return sp.toString()
}

async function get<T>(path: string): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`)
  if (!response.ok) throw new Error(`Request failed: ${response.status}`)
  return response.json() as Promise<T>
}

async function post<T>(path: string, body?: BodyInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, { method: 'POST', body })
  if (!response.ok) throw new Error(`Request failed: ${response.status}`)
  return response.json() as Promise<T>
}

export const api = {
  health: () => get<{ status: string; schema_tables: number }>('/api/health'),
  refresh: () => post<{ run_id: string | null; status: 'success' | 'skipped' }>('/api/refresh'),
  kpis: (params: { from?: string; to?: string; project?: string; include_silent?: boolean }) =>
    get<Kpis>(`/api/kpis?${toQuery(params)}`),
  timeseries: (params: { metric: string; grain: string; from?: string; to?: string; project?: string; include_silent?: boolean }) =>
    get<{ points: TimeseriesPoint[] }>(`/api/timeseries?${toQuery(params)}`),
  projects: (params?: { include_silent?: boolean }) =>
    get<PaginatedProjectsResponse>(`/api/projects?${toQuery(params ?? {})}`),
  projectThreads: (projectId: string, params: { from?: string; to?: string; sort?: string; include_silent?: boolean }) =>
    get<PaginatedThreadItemsResponse>(`/api/projects/${projectId}/threads?${toQuery(params)}`),
  allThreads: (params: {
    project?: string
    project_name?: string
    from?: string
    to?: string
    min_tokens?: number
    max_tokens?: number
    min_turns?: number
    max_turns?: number
    sort?: string
    direction?: 'asc' | 'desc'
    limit?: number
    offset?: number
    include_silent?: boolean
  }) => get<AllThreadsResponse>(`/api/threads?${toQuery(params)}`),
  searchMessages: (params: {
    q: string
    project?: string
    project_name?: string
    role?: 'user' | 'assistant'
    from?: string
    to?: string
    include_silent?: boolean
    min_score?: number
    sort?: 'score' | 'timestamp'
    limit?: number
    offset?: number
  }) => get<SearchMessagesResponse>(`/api/search/messages?${toQuery(params)}`),
  projectWorktrees: (projectId: string, params?: { from?: string; to?: string; include_silent?: boolean }) =>
    get<ProjectWorktreeSeries>(`/api/projects/${projectId}/worktrees?${toQuery(params ?? {})}`),
  threadDetail: (threadId: string, params?: { include_silent?: boolean; include_unredacted?: boolean }) =>
    get<ThreadDetail>(`/api/threads/${threadId}?${toQuery(params ?? {})}`),
  pricingSnapshots: () => get<{ active_snapshot_id: string | null; items: PricingSnapshot[] }>('/api/pricing/snapshots'),
  pricingSnapshotModels: (snapshotId: string) => get<PricingSnapshotDetail>(`/api/pricing/snapshots/${snapshotId}/models`),
  pricingModelTimeline: (model: string) => get<{ model: string; items: ModelTimelineItem[] }>(`/api/pricing/model-timeline?${toQuery({ model })}`),
  pricingCostDiagnostics: () => get<PricingCostDiagnostics>('/api/pricing/cost-diagnostics'),
}
