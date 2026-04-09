import { useMemo, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'

import { api } from '../api'
import { LineChart } from '../components/LineChart'
import { MetricCard } from '../components/MetricCard'
import { formatNumber, formatUsd } from '../lib/format'

const today = new Date().toISOString().slice(0, 10)

export function DashboardPage() {
  const [from, setFrom] = useState('2026-01-01')
  const [to, setTo] = useState(today)
  const [refreshing, setRefreshing] = useState(false)
  const queryClient = useQueryClient()

  const kpiQuery = useQuery({ queryKey: ['kpis', from, to], queryFn: () => api.kpis({ from, to }) })
  const tokenSeriesQuery = useQuery({
    queryKey: ['series-tokens', from, to],
    queryFn: () => api.timeseries({ metric: 'tokens', grain: 'day', from, to }),
  })
  const costSeriesQuery = useQuery({
    queryKey: ['series-cost', from, to],
    queryFn: () => api.timeseries({ metric: 'estimated_cost', grain: 'week', from, to }),
  })
  const projectsQuery = useQuery({ queryKey: ['projects'], queryFn: api.projects })

  const burnRate = useMemo(() => {
    const points = costSeriesQuery.data?.points ?? []
    if (!points.length) return 0
    const recent = points.slice(-4)
    return recent.reduce((sum, p) => sum + p.value, 0) / recent.length
  }, [costSeriesQuery.data?.points])

  async function handleRefresh() {
    setRefreshing(true)
    try {
      await api.refresh()
      await queryClient.invalidateQueries({ queryKey: ['kpis'] })
      await queryClient.invalidateQueries({ queryKey: ['series-tokens'] })
      await queryClient.invalidateQueries({ queryKey: ['series-cost'] })
      await queryClient.invalidateQueries({ queryKey: ['projects'] })
      await queryClient.invalidateQueries({ queryKey: ['project-threads'] })
      await queryClient.invalidateQueries({ queryKey: ['thread-detail'] })
    } finally {
      setRefreshing(false)
    }
  }

  return (
    <main className="dashboard-shell">
      <header className="topbar">
        <div>
          <h1>Codex Usage Console</h1>
          <p>Executive metrics, cost transparency, and drilldown-ready trends.</p>
        </div>
        <p><Link to="/pricing">Pricing History</Link></p>
      </header>

      <section className="filters panel">
        <label>
          From
          <input type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
        </label>
        <label>
          To
          <input type="date" value={to} onChange={(e) => setTo(e.target.value)} />
        </label>
        <button type="button" onClick={() => void handleRefresh()} disabled={refreshing}>
          {refreshing ? 'Refreshing...' : 'Trigger Refresh'}
        </button>
      </section>

      {kpiQuery.isLoading ? <p className="state">Loading metrics...</p> : null}

      <section className="metric-grid">
        <MetricCard label="Threads" value={formatNumber(kpiQuery.data?.total_threads ?? 0)} hint="Distinct threads in range" />
        <MetricCard label="Tokens" value={formatNumber(kpiQuery.data?.total_tokens ?? 0)} hint="Total token footprint" />
        <MetricCard label="Log Events" value={formatNumber(kpiQuery.data?.total_log_events ?? 0)} hint="Thread-scoped runtime log rows" />
        <MetricCard label="Chat Turns" value={formatNumber(kpiQuery.data?.total_chat_turn_events ?? 0)} hint="User/assistant message turns" />
        <MetricCard label="Estimated Cost" value={formatUsd(kpiQuery.data?.estimated_cost_usd ?? 0)} hint="Token-mapped estimate" accent />
        <MetricCard label="Reconciled Cost" value={formatUsd(kpiQuery.data?.reconciled_cost_usd ?? 0)} hint="Reported when available" />
        <MetricCard label="Reported Cost" value={formatUsd(kpiQuery.data?.reported_cost_usd ?? 0)} hint="Imported billing data" />
        <MetricCard label="Burn Rate (weekly)" value={formatUsd(burnRate)} hint="Recent 4-week average" />
      </section>

      <section className="two-col">
        <LineChart title="Daily Token Trend" points={tokenSeriesQuery.data?.points ?? []} yLabel="Tokens" color="#dd4f27" />
        <LineChart title="Weekly Estimated Cost" points={costSeriesQuery.data?.points ?? []} yLabel="USD" color="#1f7a6b" />
      </section>

      <section className="panel">
        <header className="panel-header">
          <h3>Projects</h3>
          <p>Sorted by estimated cost</p>
        </header>
        <table className="data-table">
          <thead>
            <tr>
              <th>Project</th>
              <th>Tokens</th>
              <th>Log Events</th>
              <th>Chat Turns</th>
              <th>Estimated</th>
              <th>Reported</th>
              <th>Threads</th>
              <th>Error Rate</th>
            </tr>
          </thead>
          <tbody>
            {(projectsQuery.data?.items ?? []).map((project) => (
              <tr key={project.project_id}>
                <td>
                  <Link to={'/projects/' + project.project_id}>{project.project_name}</Link>
                  <small>{project.cwd_normalized}</small>
                </td>
                <td>{formatNumber(project.tokens_total)}</td>
                <td>{formatNumber(project.log_events_total)}</td>
                <td>{formatNumber(project.chat_turn_events_total)}</td>
                <td>{formatUsd(project.estimated_cost_usd)}</td>
                <td>{formatUsd(project.reported_cost_usd)}</td>
                <td>{project.threads_active}</td>
                <td>{(project.error_rate * 100).toFixed(2)}%</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </main>
  )
}
