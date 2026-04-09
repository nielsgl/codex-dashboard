import { useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'

import { api } from '../api'
import type { ThreadItem } from '../types'
import { formatNumber, formatUsd } from '../lib/format'

type SortKey = 'thread' | 'model' | 'tokens' | 'cost' | 'confidence' | 'updated'
type SortDirection = 'asc' | 'desc'

export function ProjectPage() {
  const { projectId = '' } = useParams()
  const [search, setSearch] = useState('')
  const [modelFilter, setModelFilter] = useState('all')
  const [confidenceFilter, setConfidenceFilter] = useState('all')
  const [minTokens, setMinTokens] = useState('')
  const [sortKey, setSortKey] = useState<SortKey>('cost')
  const [sortDirection, setSortDirection] = useState<SortDirection>('desc')

  const query = useQuery({
    queryKey: ['project-threads', projectId],
    queryFn: () => api.projectThreads(projectId, {}),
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
      const confidence = row.cost_confidence.toLowerCase()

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

  return (
    <main className="dashboard-shell">
      <header className="topbar compact">
        <h1>Project Drilldown</h1>
        <p>
          <Link to="/">Back to overview</Link>
        </p>
      </header>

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
