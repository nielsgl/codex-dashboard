import { useMemo } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'

import { api } from '../api'
import { SilentThreadsToggle } from '../components/SilentThreadsToggle'
import { formatNumber, formatUsd } from '../lib/format'
import { useSilentThreads } from '../state/silentThreads'

const DEFAULT_LIMIT = 25
const WORKTREE_SEGMENT_RE = /(^|\/)worktrees(\/|$)/i

type ProjectKind = 'worktree' | 'project-root' | 'project-instance'

type ProjectMeta = {
  projectName: string
  cwdNormalized: string
  type: ProjectKind
  worktreeLabel: string
}

function toIsoDate(value: Date) {
  return value.toISOString().slice(0, 10)
}

function defaultFromDate() {
  const now = new Date()
  const from = new Date(now)
  from.setDate(now.getDate() - 30)
  return toIsoDate(from)
}

function parsePositiveNumber(raw: string | null): number | undefined {
  if (!raw) return undefined
  const parsed = Number(raw)
  if (Number.isNaN(parsed) || parsed < 0) return undefined
  return parsed
}

function basename(path: string) {
  const parts = path.split('/').filter(Boolean)
  return parts.length ? parts[parts.length - 1] : ''
}

function isWorktreePath(path: string) {
  return WORKTREE_SEGMENT_RE.test(path)
}

function classifyProjectType(cwdNormalized: string, projectName: string): ProjectKind {
  if (isWorktreePath(cwdNormalized)) return 'worktree'
  if (basename(cwdNormalized).toLowerCase() === projectName.toLowerCase()) return 'project-root'
  return 'project-instance'
}

function worktreeLabel(cwdNormalized: string) {
  const parts = cwdNormalized.split('/').filter(Boolean)
  const worktreesIndex = parts.findIndex((part) => part.toLowerCase() === 'worktrees')
  if (worktreesIndex >= 0 && parts[worktreesIndex + 1]) {
    return `wt-${parts[worktreesIndex + 1]}`
  }

  const name = basename(cwdNormalized)
  return name || 'unknown'
}

function pickCanonicalProjectId(
  items: Array<{ projectId: string; projectName: string; cwdNormalized: string }>,
) {
  if (!items.length) return ''

  const rootCandidates = items
    .filter((item) => classifyProjectType(item.cwdNormalized, item.projectName) === 'project-root')
    .map((item) => item.projectId)
    .sort((a, b) => a.localeCompare(b))

  if (rootCandidates.length) return rootCandidates[0]

  return [...items].map((item) => item.projectId).sort((a, b) => a.localeCompare(b))[0]
}

export function AllThreadsPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const { includeSilent } = useSilentThreads()

  const today = toIsoDate(new Date())
  const from = searchParams.get('from') ?? defaultFromDate()
  const to = searchParams.get('to') ?? today
  const project = searchParams.get('project') ?? ''
  const projectName = searchParams.get('project_name') ?? ''
  const sort = searchParams.get('sort') ?? 'updated'
  const direction = (searchParams.get('direction') as 'asc' | 'desc' | null) ?? 'desc'
  const limit = parsePositiveNumber(searchParams.get('limit')) ?? DEFAULT_LIMIT
  const offset = parsePositiveNumber(searchParams.get('offset')) ?? 0
  const minTokens = parsePositiveNumber(searchParams.get('min_tokens'))
  const maxTokens = parsePositiveNumber(searchParams.get('max_tokens'))
  const minTurns = parsePositiveNumber(searchParams.get('min_turns'))
  const maxTurns = parsePositiveNumber(searchParams.get('max_turns'))

  function updateParams(updates: Record<string, string | number | undefined>, resetOffset = true) {
    const next = new URLSearchParams(searchParams)

    Object.entries(updates).forEach(([key, value]) => {
      if (value === undefined || value === '') {
        next.delete(key)
      } else {
        next.set(key, String(value))
      }
    })

    if (resetOffset) {
      next.set('offset', '0')
    }

    setSearchParams(next)
  }

  const projectsQuery = useQuery({
    queryKey: ['projects', includeSilent],
    queryFn: () => api.projects({ include_silent: includeSilent }),
  })

  const query = useQuery({
    queryKey: ['all-threads', project, projectName, from, to, minTokens, maxTokens, minTurns, maxTurns, sort, direction, limit, offset, includeSilent],
    queryFn: () => api.allThreads({
      project: project || undefined,
      project_name: project ? undefined : (projectName || undefined),
      from,
      to,
      min_tokens: minTokens,
      max_tokens: maxTokens,
      min_turns: minTurns,
      max_turns: maxTurns,
      sort,
      direction,
      limit,
      offset,
      include_silent: includeSilent,
    }),
  })

  const page = Math.floor(offset / limit) + 1
  const total = query.data?.total ?? 0
  const hasNext = offset + (query.data?.items.length ?? 0) < total
  const hasPrev = offset > 0

  const projectOptions = useMemo(() => {
    return Array.from(new Set((projectsQuery.data?.items ?? []).map((group) => group.project_name))).sort((a, b) => a.localeCompare(b))
  }, [projectsQuery.data?.items])

  const projectMetaById = useMemo(() => {
    const entries = (projectsQuery.data?.items ?? []).flatMap((group) =>
      group.worktrees.map((tree) => {
        const type = classifyProjectType(tree.cwd_normalized, group.project_name)
        return [
          tree.project_id,
          {
            projectName: group.project_name,
            cwdNormalized: tree.cwd_normalized,
            type,
            worktreeLabel: worktreeLabel(tree.cwd_normalized),
          } satisfies ProjectMeta,
        ] as const
      }),
    )

    return new Map(entries)
  }, [projectsQuery.data?.items])

  const canonicalProjectIdByName = useMemo(() => {
    const grouped = new Map<string, Array<{ projectId: string; projectName: string; cwdNormalized: string }>>()
    for (const group of projectsQuery.data?.items ?? []) {
      const list = grouped.get(group.project_name) ?? []
      for (const tree of group.worktrees) {
        list.push({
          projectId: tree.project_id,
          projectName: group.project_name,
          cwdNormalized: tree.cwd_normalized,
        })
      }
      grouped.set(group.project_name, list)
    }

    const out = new Map<string, string>()
    for (const [name, items] of grouped.entries()) {
      const canonical = pickCanonicalProjectId(items)
      if (canonical) out.set(name, canonical)
    }
    return out
  }, [projectsQuery.data?.items])

  const worktreeOptions = useMemo(() => {
    return (projectsQuery.data?.items ?? [])
      .flatMap((group) =>
        group.worktrees.map((tree) => ({
          id: tree.project_id,
          projectName: group.project_name,
          label: `${worktreeLabel(tree.cwd_normalized)} (${tree.project_id})`,
        })),
      )
      .filter((option) => {
        if (!projectName) return true
        return option.projectName.toLowerCase() === projectName.toLowerCase()
      })
      .sort((a, b) => a.label.localeCompare(b.label))
  }, [projectsQuery.data?.items, projectName])

  return (
    <main className="dashboard-shell">
      <header className="topbar compact">
        <h1>All Threads</h1>
        <div className="topbar-actions">
          <SilentThreadsToggle compact />
          <Link to="/search">Search</Link>
          <Link to="/">Back to overview</Link>
        </div>
      </header>

      <section className="panel">
        <header className="panel-header row-between">
          <h3>Filters</h3>
          <span className="state">Server-side filtering, sorting, and pagination</span>
        </header>

        <div className="datatable-controls">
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
                const selectedId = e.target.value
                const selected = worktreeOptions.find((option) => option.id === selectedId)
                updateParams({
                  project: selectedId || undefined,
                  project_name: selected ? selected.projectName : projectName || undefined,
                })
              }}
            >
              <option value="">All worktrees</option>
              {worktreeOptions.map((option) => (
                <option key={option.id} value={option.id}>{option.label}</option>
              ))}
            </select>
          </label>

          <label>
            From
            <input type="date" value={from} onChange={(e) => updateParams({ from: e.target.value })} />
          </label>

          <label>
            To
            <input type="date" value={to} onChange={(e) => updateParams({ to: e.target.value })} />
          </label>

          <label>
            Min Tokens
            <input type="number" min={0} value={minTokens ?? ''} onChange={(e) => updateParams({ min_tokens: e.target.value || undefined })} />
          </label>

          <label>
            Max Tokens
            <input type="number" min={0} value={maxTokens ?? ''} onChange={(e) => updateParams({ max_tokens: e.target.value || undefined })} />
          </label>

          <label>
            Min Turns
            <input type="number" min={0} value={minTurns ?? ''} onChange={(e) => updateParams({ min_turns: e.target.value || undefined })} />
          </label>

          <label>
            Max Turns
            <input type="number" min={0} value={maxTurns ?? ''} onChange={(e) => updateParams({ max_turns: e.target.value || undefined })} />
          </label>

          <label>
            Sort
            <select value={sort} onChange={(e) => updateParams({ sort: e.target.value })}>
              <option value="updated">Updated</option>
              <option value="created">Created</option>
              <option value="cost">Cost</option>
              <option value="tokens">Tokens</option>
              <option value="turns">Turns</option>
              <option value="project">Project</option>
            </select>
          </label>

          <label>
            Direction
            <select value={direction} onChange={(e) => updateParams({ direction: e.target.value })}>
              <option value="desc">Desc</option>
              <option value="asc">Asc</option>
            </select>
          </label>

          <label>
            Page Size
            <select value={limit} onChange={(e) => updateParams({ limit: Number(e.target.value) })}>
              <option value={25}>25</option>
              <option value={50}>50</option>
              <option value={100}>100</option>
            </select>
          </label>
        </div>
      </section>

      <section className="panel">
        <header className="panel-header row-between">
          <h3>Threads</h3>
          <span className="state">Showing {query.data?.items.length ?? 0} of {total}</span>
        </header>

        {query.isLoading ? <p className="state">Loading threads...</p> : null}
        {query.isError ? <p className="state">Could not load threads.</p> : null}

        <table className="data-table">
          <thead>
            <tr>
              <th>Thread</th>
              <th>Project</th>
              <th>Worktree</th>
              <th>Type</th>
              <th>Model</th>
              <th>Tokens</th>
              <th>Turns</th>
              <th>Cost</th>
              <th>Confidence</th>
              <th>Updated</th>
            </tr>
          </thead>
          <tbody>
            {(query.data?.items ?? []).map((row) => (
              <tr key={row.thread_id}>
                <td>
                  <Link to={'/threads/' + row.thread_id}>{row.title_redacted || row.thread_id}</Link>
                  <small>{row.thread_id}</small>
                </td>
                <td>
                  <Link to={'/projects/' + (canonicalProjectIdByName.get(row.project_name) ?? row.project_id)}>{row.project_name}</Link>
                </td>
                <td>
                  <Link to={'/projects/' + row.project_id}>{projectMetaById.get(row.project_id)?.worktreeLabel ?? row.project_id}</Link>
                  <small>{row.project_id}</small>
                </td>
                <td>{projectMetaById.get(row.project_id)?.type ?? 'project-instance'}</td>
                <td>{row.model ?? '-'}</td>
                <td>{formatNumber(row.tokens_total)}</td>
                <td>{formatNumber(row.chat_turn_events_total)}</td>
                <td>{formatUsd(row.cost_usd)}</td>
                <td><span className={'badge badge-' + row.cost_confidence}>{row.cost_confidence}</span></td>
                <td>{new Date(row.updated_at).toLocaleString()}</td>
              </tr>
            ))}
          </tbody>
        </table>

        <div className="pager-row">
          <button type="button" className="ghost-button" onClick={() => updateParams({ offset: Math.max(offset - limit, 0) }, false)} disabled={!hasPrev}>Previous</button>
          <span className="state">Page {page}</span>
          <button type="button" className="ghost-button" onClick={() => updateParams({ offset: offset + limit }, false)} disabled={!hasNext}>Next</button>
        </div>
      </section>
    </main>
  )
}
