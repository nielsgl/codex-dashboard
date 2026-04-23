import { useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'

import { api } from '../api'
import { MultiLineChart } from '../components/MultiLineChart'
import { SparklineChart } from '../components/SparklineChart'
import { SilentThreadsToggle } from '../components/SilentThreadsToggle'
import type { ThreadItem } from '../types'
import { formatNumber, formatUsd } from '../lib/format'
import { useSilentThreads } from '../state/silentThreads'

type SortKey = 'thread' | 'model' | 'tokens' | 'cost' | 'confidence' | 'updated'
type SortDirection = 'asc' | 'desc'

const WORKTREE_COLORS = ['#dd4f27', '#0b7f7b', '#5068a5', '#a23b72', '#2f8f5b', '#b86b2e']
const WORKTREE_HINT = '/.codex/worktrees/'

function worktreeLabel(path: string) {
  const index = path.indexOf(WORKTREE_HINT)
  if (index >= 0) {
    const suffix = path.slice(index + WORKTREE_HINT.length)
    const token = suffix.split('/')[0]
    if (token) return `wt-${token}`
  }
  const parts = path.split('/').filter(Boolean)
  return parts.length ? parts[parts.length - 1] : 'main'
}

export function ProjectPage() {
  const { projectId = '' } = useParams()
  const today = new Date()
  const defaultFrom = new Date(today)
  defaultFrom.setDate(today.getDate() - 90)
  const [search, setSearch] = useState('')
  const [modelFilter, setModelFilter] = useState('all')
  const [confidenceFilter, setConfidenceFilter] = useState('all')
  const [minTokens, setMinTokens] = useState('')
  const [sortKey, setSortKey] = useState<SortKey>('cost')
  const [sortDirection, setSortDirection] = useState<SortDirection>('desc')
  const [from, setFrom] = useState(defaultFrom.toISOString().slice(0, 10))
  const [to, setTo] = useState(today.toISOString().slice(0, 10))
  const [showLegend, setShowLegend] = useState(false)
  const { includeSilent } = useSilentThreads()

  const query = useQuery({
    queryKey: ['project-threads', projectId, includeSilent],
    queryFn: () => api.projectThreads(projectId, { include_silent: includeSilent }),
    enabled: Boolean(projectId),
  })

  const worktreesQuery = useQuery({
    queryKey: ['project-worktrees', projectId, from, to, includeSilent],
    queryFn: () => api.projectWorktrees(projectId, { from, to, include_silent: includeSilent }),
    enabled: Boolean(projectId),
  })

  const rows = query.data?.items ?? []

  const modelOptions = useMemo(() => {
    return Array.from(new Set(rows.map((row) => row.model ?? '-'))).sort((a, b) => a.localeCompare(b))
  }, [rows])

  const confidenceOptions = useMemo(() => {
    return Array.from(new Set(rows.map((row) => row.cost_confidence))).sort((a, b) => a.localeCompare(b))
  }, [rows])

  const filteredAndSortedRows = useMemo(() => {
    const needle = search.trim().toLowerCase()
    const minTokenValue = Number(minTokens)

    const filtered = rows.filter((row) => {
      const threadLabel = (row.title_redacted || row.thread_id).toLowerCase()
      const model = (row.model ?? '-').toLowerCase()

      if (needle) {
        const matchesSearch = threadLabel.includes(needle) || row.thread_id.toLowerCase().includes(needle) || model.includes(needle)
        if (!matchesSearch) return false
      }

      if (modelFilter !== 'all' && (row.model ?? '-') !== modelFilter) return false
      if (confidenceFilter !== 'all' && row.cost_confidence !== confidenceFilter) return false
      if (minTokens && !Number.isNaN(minTokenValue) && row.tokens_total < minTokenValue) return false

      return true
    })

    const sorted = [...filtered].sort((a, b) => compareRows(a, b, sortKey))
    return sortDirection === 'asc' ? sorted : sorted.reverse()
  }, [rows, search, modelFilter, confidenceFilter, minTokens, sortKey, sortDirection])

  function compareRows(a: ThreadItem, b: ThreadItem, key: SortKey) {
    if (key === 'thread') {
      return (a.title_redacted || a.thread_id).localeCompare(b.title_redacted || b.thread_id)
    }
    if (key === 'model') {
      return (a.model ?? '-').localeCompare(b.model ?? '-')
    }
    if (key === 'tokens') {
      return a.tokens_total - b.tokens_total
    }
    if (key === 'cost') {
      return a.cost_usd - b.cost_usd
    }
    if (key === 'confidence') {
      return a.cost_confidence.localeCompare(b.cost_confidence)
    }

    return new Date(a.updated_at).getTime() - new Date(b.updated_at).getTime()
  }

  function toggleSort(nextKey: SortKey) {
    if (sortKey === nextKey) {
      setSortDirection((prev) => (prev === 'asc' ? 'desc' : 'asc'))
      return
    }
    setSortKey(nextKey)
    setSortDirection(nextKey === 'thread' || nextKey === 'model' || nextKey === 'confidence' ? 'asc' : 'desc')
  }

  function sortLabel(key: SortKey) {
    if (sortKey !== key) return '↕'
    return sortDirection === 'asc' ? '↑' : '↓'
  }

  const worktreeSeries = useMemo(() => {
    const worktrees = worktreesQuery.data?.worktrees ?? []
    const tokensSeries = worktrees.map((tree, index) => ({
      name: worktreeLabel(tree.cwd_normalized),
      points: worktreesQuery.data?.series.tokens.by_worktree[tree.project_id] ?? [],
      color: WORKTREE_COLORS[index % WORKTREE_COLORS.length],
    }))
    const costSeries = worktrees.map((tree, index) => ({
      name: worktreeLabel(tree.cwd_normalized),
      points: worktreesQuery.data?.series.estimated_cost.by_worktree[tree.project_id] ?? [],
      color: WORKTREE_COLORS[index % WORKTREE_COLORS.length],
    }))

    return { tokensSeries, costSeries }
  }, [worktreesQuery.data])

  const totals = useMemo(() => {
    const tokens = worktreesQuery.data?.series.tokens.total ?? []
    const cost = worktreesQuery.data?.series.estimated_cost.total ?? []
    const latestTokens = tokens.length ? tokens[tokens.length - 1].value : 0
    const latestCost = cost.length ? cost[cost.length - 1].value : 0
    return { latestTokens, latestCost }
  }, [worktreesQuery.data])

  return (
    <main className="dashboard-shell">
      <header className="topbar compact">
        <h1>Project Drilldown</h1>
        <div className="topbar-actions">
          <SilentThreadsToggle compact />
          <Link to="/search">Search</Link>
          <Link to="/">Back to overview</Link>
        </div>
      </header>

      <section className="panel">
        <header className="panel-header row-between">
          <h3>Worktree Pulse</h3>
          <div className="panel-actions">
            <button type="button" className="ghost-button" onClick={() => setShowLegend((prev) => !prev)}>
              {showLegend ? 'Hide worktree key' : 'Show worktree key'}
            </button>
            <span className="state">{worktreesQuery.data?.worktrees.length ?? 0} worktrees</span>
          </div>
        </header>

        <div className="filters">
          <label>
            From
            <input type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
          </label>
          <label>
            To
            <input type="date" value={to} onChange={(e) => setTo(e.target.value)} />
          </label>
        </div>

        {worktreesQuery.isLoading ? <p className="state">Loading worktrees...</p> : null}

        <div className="worktree-totals">
          <div>
            <span>Total Tokens</span>
            <strong>{formatNumber(totals.latestTokens)}</strong>
          </div>
          <div>
            <span>Total Estimated Cost</span>
            <strong>{formatUsd(totals.latestCost)}</strong>
          </div>
        </div>

        {showLegend ? (
          <div className="worktree-legend-drawer">
            <div className="worktree-legend">
              {(worktreesQuery.data?.worktrees ?? []).map((tree, index) => (
                <span key={tree.project_id} className="worktree-chip">
                  <span className="worktree-swatch" style={{ background: WORKTREE_COLORS[index % WORKTREE_COLORS.length] }} />
                  <strong>{worktreeLabel(tree.cwd_normalized)}</strong>
                  <span>{tree.cwd_normalized}</span>
                </span>
              ))}
            </div>
          </div>
        ) : null}

        <section className="two-col">
          <MultiLineChart title="Tokens by Worktree" series={worktreeSeries.tokensSeries} yLabel="Tokens" stacked variant="bar" />
          <MultiLineChart title="Estimated Cost by Worktree" series={worktreeSeries.costSeries} yLabel="USD" stacked variant="bar" />
        </section>

        <table className="data-table worktree-table">
          <thead>
            <tr>
              <th>Worktree</th>
              <th>Trend</th>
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
            {(worktreesQuery.data?.worktrees ?? []).map((tree, index) => (
              <tr key={tree.project_id}>
                <td>
                  <span className="worktree-swatch" style={{ background: WORKTREE_COLORS[index % WORKTREE_COLORS.length] }} />
                  <Link to={'/projects/' + tree.project_id}>{tree.project_name}</Link>
                  <small>{tree.cwd_normalized}</small>
                </td>
                <td className="sparkline-cell">
                  <SparklineChart
                    points={worktreesQuery.data?.series.tokens.by_worktree[tree.project_id] ?? []}
                    color={WORKTREE_COLORS[index % WORKTREE_COLORS.length]}
                  />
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
      </section>

      <section className="panel">
        <header className="panel-header row-between">
          <h3>Threads for {projectId}</h3>
          <span className="state">Showing {filteredAndSortedRows.length} of {rows.length}</span>
        </header>

        <div className="datatable-controls">
          <label>
            Search
            <input
              type="text"
              placeholder="Thread title, id, or model"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </label>
          <label>
            Model
            <select value={modelFilter} onChange={(e) => setModelFilter(e.target.value)}>
              <option value="all">All</option>
              {modelOptions.map((value) => (
                <option key={value} value={value}>{value}</option>
              ))}
            </select>
          </label>
          <label>
            Confidence
            <select value={confidenceFilter} onChange={(e) => setConfidenceFilter(e.target.value)}>
              <option value="all">All</option>
              {confidenceOptions.map((value) => (
                <option key={value} value={value}>{value}</option>
              ))}
            </select>
          </label>
          <label>
            Min Tokens
            <input
              type="number"
              min={0}
              value={minTokens}
              onChange={(e) => setMinTokens(e.target.value)}
            />
          </label>
          <button type="button" className="datatable-reset" onClick={() => {
            setSearch('')
            setModelFilter('all')
            setConfidenceFilter('all')
            setMinTokens('')
            setSortKey('cost')
            setSortDirection('desc')
          }}>
            Reset
          </button>
        </div>

        <table className="data-table">
          <thead>
            <tr>
              <th><button type="button" className="sort-button" onClick={() => toggleSort('thread')}>Thread {sortLabel('thread')}</button></th>
              <th><button type="button" className="sort-button" onClick={() => toggleSort('model')}>Model {sortLabel('model')}</button></th>
              <th><button type="button" className="sort-button" onClick={() => toggleSort('tokens')}>Tokens {sortLabel('tokens')}</button></th>
              <th><button type="button" className="sort-button" onClick={() => toggleSort('cost')}>Cost {sortLabel('cost')}</button></th>
              <th><button type="button" className="sort-button" onClick={() => toggleSort('confidence')}>Confidence {sortLabel('confidence')}</button></th>
              <th><button type="button" className="sort-button" onClick={() => toggleSort('updated')}>Updated {sortLabel('updated')}</button></th>
            </tr>
          </thead>
          <tbody>
            {filteredAndSortedRows.map((thread) => (
              <tr key={thread.thread_id}>
                <td>
                  <Link to={'/threads/' + thread.thread_id}>{thread.title_redacted || thread.thread_id}</Link>
                </td>
                <td>{thread.model ?? '-'}</td>
                <td>{formatNumber(thread.tokens_total)}</td>
                <td>{formatUsd(thread.cost_usd)}</td>
                <td>
                  <span className={'badge badge-' + thread.cost_confidence}>{thread.cost_confidence}</span>
                </td>
                <td>{thread.updated_at.slice(0, 10)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </main>
  )
}
