import type { Kpis, ModelTimelineItem, PricingCostDiagnostics, PricingSnapshot, PricingSnapshotDetail, ProjectItem, ThreadDetail, ThreadItem, TimeseriesPoint } from './types'

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? 'http://127.0.0.1:8000'

function toQuery(params: Record<string, string | undefined>) {
  const sp = new URLSearchParams()
  Object.entries(params).forEach(([k, v]) => {
    if (v) sp.append(k, v)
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
  refresh: () => post<{ run_id: string; status: string }>('/api/refresh'),
  kpis: (params: { from?: string; to?: string; project?: string }) =>
    get<Kpis>(`/api/kpis?${toQuery(params)}`),
  timeseries: (params: { metric: string; grain: string; from?: string; to?: string; project?: string }) =>
    get<{ points: TimeseriesPoint[] }>(`/api/timeseries?${toQuery(params)}`),
  projects: () => get<{ items: ProjectItem[] }>('/api/projects'),
  projectThreads: (projectId: string, params: { from?: string; to?: string; sort?: string }) =>
    get<{ items: ThreadItem[] }>(`/api/projects/${projectId}/threads?${toQuery(params)}`),
  threadDetail: (threadId: string) => get<ThreadDetail>(`/api/threads/${threadId}`),
  pricingSnapshots: () => get<{ active_snapshot_id: string | null; items: PricingSnapshot[] }>('/api/pricing/snapshots'),
  pricingSnapshotModels: (snapshotId: string) => get<PricingSnapshotDetail>(`/api/pricing/snapshots/${snapshotId}/models`),
  pricingModelTimeline: (model: string) => get<{ model: string; items: ModelTimelineItem[] }>(`/api/pricing/model-timeline?${toQuery({ model })}`),
  pricingCostDiagnostics: () => get<PricingCostDiagnostics>('/api/pricing/cost-diagnostics'),
}
