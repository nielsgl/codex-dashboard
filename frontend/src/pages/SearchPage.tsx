import { Link, useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'

import { api } from '../api'
import { SilentThreadsToggle } from '../components/SilentThreadsToggle'
import { useSilentThreads } from '../state/silentThreads'

const DEFAULT_LIMIT = 50

function parsePositive(raw: string | null): number | undefined {
  if (!raw) return undefined
  const n = Number(raw)
  if (Number.isNaN(n) || n < 0) return undefined
  return n
}

export function SearchPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const { includeSilent } = useSilentThreads()

  const q = searchParams.get('q') ?? ''
  const project = searchParams.get('project') ?? ''
  const projectName = searchParams.get('project_name') ?? ''
  const role = (searchParams.get('role') as 'user' | 'assistant' | null) ?? null
  const from = searchParams.get('from') ?? ''
  const to = searchParams.get('to') ?? ''
  const sort = (searchParams.get('sort') as 'score' | 'timestamp' | null) ?? 'score'
  const minScore = parsePositive(searchParams.get('min_score'))
  const limit = parsePositive(searchParams.get('limit')) ?? DEFAULT_LIMIT
  const offset = parsePositive(searchParams.get('offset')) ?? 0

  function updateParams(updates: Record<string, string | number | undefined>, resetOffset = true) {
    const next = new URLSearchParams(searchParams)
    Object.entries(updates).forEach(([key, value]) => {
      if (value === undefined || value === '') {
        next.delete(key)
      } else {
        next.set(key, String(value))
      }
    })
    if (resetOffset) next.set('offset', '0')
    setSearchParams(next)
  }

  const projectsQuery = useQuery({
    queryKey: ['projects', includeSilent],
    queryFn: () => api.projects({ include_silent: includeSilent }),
  })

  const searchQuery = useQuery({
    queryKey: ['search-messages', q, project, projectName, role, from, to, sort, minScore, limit, offset, includeSilent],
    queryFn: () => api.searchMessages({
      q,
      project: project || undefined,
      project_name: project ? undefined : (projectName || undefined),
      role: role ?? undefined,
      from: from || undefined,
      to: to || undefined,
      sort,
      min_score: minScore,
      limit,
      offset,
      include_silent: includeSilent,
    }),
    enabled: q.trim().length >= 2,
  })

  const total = searchQuery.data?.total ?? 0
  const pageItems = searchQuery.data?.items ?? []
  const hasPrev = offset > 0
  const hasNext = offset + pageItems.length < total
  const groupedItems = pageItems.reduce((acc, item) => {
    const key = item.thread_id
    const bucket = acc.get(key) ?? []
    bucket.push(item)
    acc.set(key, bucket)
    return acc
  }, new Map<string, typeof pageItems>())

  const projectOptions = (projectsQuery.data?.items ?? []).map((item) => item.project_name).sort((a, b) => a.localeCompare(b))
  const worktreeOptions = (projectsQuery.data?.items ?? [])
    .flatMap((group) => group.worktrees.map((tree) => ({ projectId: tree.project_id, projectName: group.project_name, label: `${group.project_name} (${tree.project_id})` })))
    .filter((item) => !projectName || item.projectName.toLowerCase() === projectName.toLowerCase())
    .sort((a, b) => a.label.localeCompare(b.label))

  return (
    <main className="dashboard-shell">
      <header className="topbar compact">
        <h1>Conversation Search</h1>
        <div className="topbar-actions">
          <SilentThreadsToggle compact />
          <Link to="/">Back to overview</Link>
        </div>
      </header>

      <section className="panel">
        <header className="panel-header row-between">
          <h3>Search Filters</h3>
          <span className="state">Case-insensitive, stemmed, fuzzy ranking</span>
        </header>
        <div className="datatable-controls">
          <label>
            Query
            <input
              type="text"
              value={q}
              placeholder="e.g. implement workflow"
              onChange={(e) => updateParams({ q: e.target.value })}
            />
          </label>

          <label>
            Project
            <select value={projectName} onChange={(e) => updateParams({ project_name: e.target.value, project: undefined })}>
              <option value="">All projects</option>
              {projectOptions.map((option) => (
                <option key={option} value={option}>{option}</option>
              ))}
            </select>
          </label>

          <label>
            Worktree
            <select
              value={project}
              onChange={(e) => {
                const selected = worktreeOptions.find((item) => item.projectId === e.target.value)
                updateParams({
                  project: e.target.value || undefined,
                  project_name: selected ? selected.projectName : projectName || undefined,
                })
              }}
            >
              <option value="">All worktrees</option>
              {worktreeOptions.map((option) => (
                <option key={option.projectId} value={option.projectId}>{option.label}</option>
              ))}
            </select>
          </label>

          <label>
            Role
            <select value={role ?? ''} onChange={(e) => updateParams({ role: e.target.value || undefined })}>
              <option value="">Both</option>
              <option value="user">User</option>
              <option value="assistant">Assistant</option>
            </select>
          </label>

          <label>
            From
            <input type="date" value={from} onChange={(e) => updateParams({ from: e.target.value || undefined })} />
          </label>

          <label>
            To
            <input type="date" value={to} onChange={(e) => updateParams({ to: e.target.value || undefined })} />
          </label>

          <label>
            Sort
            <select value={sort} onChange={(e) => updateParams({ sort: e.target.value || undefined })}>
              <option value="score">Score</option>
              <option value="timestamp">Timestamp</option>
            </select>
          </label>

          <label>
            Min Score
            <input type="number" step="0.01" min={0} max={1} value={minScore ?? ''} onChange={(e) => updateParams({ min_score: e.target.value || undefined })} />
          </label>

          <label>
            Page Size
            <input type="number" min={1} max={500} value={limit} onChange={(e) => updateParams({ limit: e.target.value || DEFAULT_LIMIT })} />
          </label>
        </div>
      </section>

      <section className="panel">
        <header className="panel-header row-between">
          <h3>Results</h3>
          <span className="state">{q.trim().length < 2 ? 'Enter at least 2 characters to search' : `${total} matches`}</span>
        </header>

        {searchQuery.isLoading ? <p className="state">Searching...</p> : null}
        {searchQuery.isError ? <p className="state">Search request failed.</p> : null}

        {!searchQuery.isLoading && !searchQuery.isError && q.trim().length >= 2 && pageItems.length === 0 ? (
          <>
            <p className="state">No matches found for this query/filter set.</p>
            {(minScore ?? 0) >= 0.5 ? (
              <p className="state">Try lowering Min Score (for example to 0.2) to include weaker fuzzy matches.</p>
            ) : null}
          </>
        ) : null}

        {pageItems.length > 0 ? (
          <div className="search-groups">
            {Array.from(groupedItems.entries()).map(([threadId, matches]) => (
              <article key={threadId} className="panel">
                <header className="panel-header row-between">
                  <div>
                    <strong><Link to={`/threads/${threadId}`}>{threadId}</Link></strong>
                    <p>{matches[0].project_name} · {matches[0].project_id}</p>
                    <small>{matches[0].session_directory ?? '-'}</small>
                  </div>
                  <span className="state">{matches.length} matches</span>
                </header>
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Role</th>
                      <th>When</th>
                      <th>Score</th>
                      <th>Snippet</th>
                    </tr>
                  </thead>
                  <tbody>
                    {matches.map((item) => (
                      <tr key={`${item.thread_id}-${item.message_timestamp}-${item.role}-${item.score}`}>
                        <td><span className={`badge badge-${item.role}`}>{item.role}</span></td>
                        <td>{new Date(item.message_timestamp).toLocaleString()}</td>
                        <td>{item.score.toFixed(3)}</td>
                        <td>{item.snippet}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </article>
            ))}
          </div>
        ) : null}

        <div className="pagination">
          <button type="button" className="ghost-button" disabled={!hasPrev} onClick={() => updateParams({ offset: Math.max(0, offset - limit) }, false)}>
            Prev
          </button>
          <span className="state">Offset {offset}</span>
          <button type="button" className="ghost-button" disabled={!hasNext} onClick={() => updateParams({ offset: offset + limit }, false)}>
            Next
          </button>
        </div>
      </section>
    </main>
  )
}
