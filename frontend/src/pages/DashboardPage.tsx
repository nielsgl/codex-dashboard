import { Fragment, useMemo, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'

import { api } from '../api'
import { LineChart } from '../components/LineChart'
import { MetricCard } from '../components/MetricCard'
import { SilentThreadsToggle } from '../components/SilentThreadsToggle'
import { formatNumber, formatUsd } from '../lib/format'
import { useSilentThreads } from '../state/silentThreads'

const today = new Date().toISOString().slice(0, 10)

export function DashboardPage() {
  const [from, setFrom] = useState('2026-01-01')
  const [to, setTo] = useState(today)
  const [refreshing, setRefreshing] = useState(false)
  const [expanded, setExpanded] = useState<Record<string, boolean>>({})
  const queryClient = useQueryClient()
  const { includeSilent } = useSilentThreads()

  const kpiQuery = useQuery({ queryKey: ['kpis', from, to, includeSilent], queryFn: () => api.kpis({ from, to, include_silent: includeSilent }) })
  const tokenSeriesQuery = useQuery({
    queryKey: ['series-tokens', from, to, includeSilent],
    queryFn: () => api.timeseries({ metric: 'tokens', grain: 'day', from, to, include_silent: includeSilent }),
  })
  const costSeriesQuery = useQuery({
    queryKey: ['series-cost', from, to, includeSilent],
    queryFn: () => api.timeseries({ metric: 'estimated_cost', grain: 'week', from, to, include_silent: includeSilent }),
  })
  const projectsQuery = useQuery({ queryKey: ['projects', includeSilent], queryFn: () => api.projects({ include_silent: includeSilent }) })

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

  function toggleExpanded(projectName: string) {
    setExpanded((prev) => ({ ...prev, [projectName]: !prev[projectName] }))
  }

  return (
    <main className="dashboard-shell">
      <header className="topbar">
        <div>
          <h1>Codex Usage Console</h1>
          <p>Executive metrics, cost transparency, and drilldown-ready trends.</p>
        </div>
        <div className="topbar-actions">
          <SilentThreadsToggle />
          <Link to="/threads">All Threads</Link>
          <Link to="/pricing">Pricing History</Link>
        </div>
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
            {(projectsQuery.data?.items ?? []).map((project) => {
              const isExpanded = Boolean(expanded[project.project_name])
              return (
                <Fragment key={project.project_name}>
                  <tr className="project-group-row">
                    <td>
                      <button
                        type="button"
                        className="expand-button"
                        onClick={() => toggleExpanded(project.project_name)}
                        aria-label={isExpanded ? 'Collapse worktrees' : 'Expand worktrees'}
                      >
                        {isExpanded ? '▾' : '▸'}
                      </button>
                      <span className="project-name">{project.project_name}</span>
                      <small>{project.worktrees.length} worktrees</small>
                    </td>
                    <td>{formatNumber(project.tokens_total)}</td>
                    <td>{formatNumber(project.log_events_total)}</td>
                    <td>{formatNumber(project.chat_turn_events_total)}</td>
                    <td>{formatUsd(project.estimated_cost_usd)}</td>
                    <td>{formatUsd(project.reported_cost_usd)}</td>
                    <td>{project.threads_active}</td>
                    <td>{(project.error_rate * 100).toFixed(2)}%</td>
                  </tr>
                  {isExpanded ? (
                    <tr className="worktree-row">
                      <td colSpan={8}>
                        <div className="worktree-panel">
                          <table className="data-table worktree-table">
                            <thead>
                              <tr>
                                <th>Worktree</th>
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
                              {project.worktrees.map((tree) => (
                                <tr key={tree.project_id}>
                                  <td>
                                    <Link to={'/projects/' + tree.project_id}>{tree.project_name}</Link>
                                    <small>{tree.cwd_normalized}</small>
                                  </td>
                                  <td>{formatNumber(tree.tokens_total)}</td>
                                  <td>{formatNumber(tree.log_events_total)}</td>
                                  <td>{formatNumber(tree.chat_turn_events_total)}</td>
                                  <td>{formatUsd(tree.estimated_cost_usd)}</td>
                                  <td>{formatUsd(tree.reported_cost_usd)}</td>
                                  <td>{tree.threads_active}</td>
                                  <td>{(tree.error_rate * 100).toFixed(2)}%</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </td>
                    </tr>
                  ) : null}
                </Fragment>
              )
            })}
          </tbody>
        </table>
      </section>
    </main>
  )
}
