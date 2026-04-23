import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

import { api } from '../api'
import { LineChart } from '../components/LineChart'
import { SilentThreadsToggle } from '../components/SilentThreadsToggle'
import { formatNumber, formatUsd } from '../lib/format'
import { useSilentThreads } from '../state/silentThreads'

export function ThreadPage() {
  const { threadId = '' } = useParams()
  const { includeSilent } = useSilentThreads()
  const [showTranscript, setShowTranscript] = useState(true)
  const [showUnredacted, setShowUnredacted] = useState(false)
  const [unredactedNotice, setUnredactedNotice] = useState<string | null>(null)
  const query = useQuery({
    queryKey: ['thread-detail', threadId, includeSilent, showUnredacted],
    queryFn: () => api.threadDetail(threadId, {
      include_silent: includeSilent,
      include_unredacted: showUnredacted,
    }),
    enabled: Boolean(threadId),
  })

  if (query.isLoading) {
    return <main className="dashboard-shell"><p className="state">Loading thread...</p></main>
  }

  if (query.isError) {
    return (
      <main className="dashboard-shell">
        <header className="topbar compact">
          <h1>Thread Detail</h1>
          <div className="topbar-actions">
            <SilentThreadsToggle compact />
            <Link to="/">Back to overview</Link>
          </div>
        </header>
        <p className="state">Thread missing or filtered by settings.</p>
      </main>
    )
  }

  if (!query.data) {
    return <main className="dashboard-shell"><p className="state">No data</p></main>
  }

  const timeline = query.data.timeline
  const tokenUsage = query.data.thread.token_usage
  const chatBreakdown = query.data.thread.chat_turn_breakdown
  const transcript = query.data.thread.transcript
  const canViewUnredacted = Boolean(query.data.thread.can_view_unredacted)
  const transcriptMode = query.data.thread.transcript_mode ?? 'redacted'
  const denominator = tokenUsage?.total_tokens || 1

  function handleToggleUnredacted() {
    if (!canViewUnredacted) {
      setUnredactedNotice('Unredacted mode is disabled. Set CODEX_DASHBOARD_UNREDACTED_VIEWING_ENABLED=true and restart backend.')
      return
    }
    setUnredactedNotice(null)
    setShowUnredacted((prev) => !prev)
  }

  return (
    <main className="dashboard-shell">
      <header className="topbar compact">
        <h1>Thread Detail</h1>
        <div className="topbar-actions">
          <SilentThreadsToggle compact />
          <Link to="/search">Search</Link>
          <Link to={'/projects/' + query.data.thread.project_id}>Back to {query.data.thread.project_name ?? query.data.thread.project_id}</Link>
        </div>
      </header>

      <section className="panel metadata-grid">
        <div><span>Thread ID</span><strong>{query.data.thread.thread_id}</strong></div>
        <div><span>Project</span><strong>{query.data.thread.project_name ?? query.data.thread.project_id}</strong></div>
        <div><span>Session Directory</span><strong>{query.data.thread.session_directory ?? '-'}</strong></div>
        <div><span>Model</span><strong>{query.data.thread.model ?? '-'}</strong></div>
        <div><span>Provider</span><strong>{query.data.thread.model_provider ?? '-'}</strong></div>
        <div><span>Reasoning</span><strong>{query.data.thread.reasoning_effort ?? '-'}</strong></div>
        <div><span>CLI Version</span><strong>{query.data.thread.cli_version ?? '-'}</strong></div>
        <div><span>Archived</span><strong>{query.data.thread.archived ? 'yes' : 'no'}</strong></div>
      </section>

      <section className="panel">
        <header className="panel-header">
          <h3>Token Usage Breakdown</h3>
          <p>Latest rollout token_count snapshot</p>
        </header>
        {tokenUsage ? (
          <div className="token-breakdown-grid">
            <div className="token-breakdown-row">
              <span>Total</span>
              <strong>{formatNumber(tokenUsage.total_tokens)}</strong>
              <div className="token-breakdown-track"><div className="token-breakdown-fill token-fill-total" style={{ width: '100%' }} /></div>
            </div>
            <div className="token-breakdown-row">
              <span>Input</span>
              <strong>{formatNumber(tokenUsage.input_tokens)}</strong>
              <div className="token-breakdown-track"><div className="token-breakdown-fill token-fill-input" style={{ width: `${Math.min(100, (tokenUsage.input_tokens / denominator) * 100)}%` }} /></div>
            </div>
            <div className="token-breakdown-row">
              <span>Cached Input</span>
              <strong>{formatNumber(tokenUsage.cached_input_tokens)}</strong>
              <div className="token-breakdown-track"><div className="token-breakdown-fill token-fill-cached" style={{ width: `${Math.min(100, (tokenUsage.cached_input_tokens / denominator) * 100)}%` }} /></div>
            </div>
            <div className="token-breakdown-row">
              <span>Output</span>
              <strong>{formatNumber(tokenUsage.output_tokens)}</strong>
              <div className="token-breakdown-track"><div className="token-breakdown-fill token-fill-output" style={{ width: `${Math.min(100, (tokenUsage.output_tokens / denominator) * 100)}%` }} /></div>
            </div>
            <div className="token-breakdown-row">
              <span>Reasoning Output</span>
              <strong>{formatNumber(tokenUsage.reasoning_output_tokens)}</strong>
              <div className="token-breakdown-track"><div className="token-breakdown-fill token-fill-reasoning" style={{ width: `${Math.min(100, (tokenUsage.reasoning_output_tokens / denominator) * 100)}%` }} /></div>
            </div>
          </div>
        ) : (
          <p className="state">No rollout token breakdown available for this thread yet.</p>
        )}
      </section>

      <section className="panel">
        <header className="panel-header">
          <h3>Chat Turn Breakdown</h3>
          <p>User/assistant message items and unique turn contexts</p>
        </header>
        {chatBreakdown ? (
          <>
            <div className="token-breakdown-grid">
              <div className="token-breakdown-row">
                <span>User Messages</span>
                <strong>{formatNumber(chatBreakdown.user_messages)}</strong>
              </div>
              <div className="token-breakdown-row">
                <span>Assistant Messages</span>
                <strong>{formatNumber(chatBreakdown.assistant_messages)}</strong>
              </div>
              <div className="token-breakdown-row">
                <span>Total Chat Turns</span>
                <strong>{formatNumber(chatBreakdown.total_messages)}</strong>
              </div>
              <div className="token-breakdown-row">
                <span>Turn Context Count (unique turn_id)</span>
                <strong>{formatNumber(chatBreakdown.turn_context_count)}</strong>
              </div>
            </div>

            {chatBreakdown.daily.length ? (
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Date</th>
                    <th>User</th>
                    <th>Assistant</th>
                    <th>Total</th>
                  </tr>
                </thead>
                <tbody>
                  {chatBreakdown.daily.map((item) => (
                    <tr key={item.date}>
                      <td>{item.date}</td>
                      <td>{item.user_messages}</td>
                      <td>{item.assistant_messages}</td>
                      <td>{item.total_messages}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : null}
          </>
        ) : (
          <p className="state">No rollout chat-turn breakdown available for this thread yet.</p>
        )}
      </section>

      <section className="panel">
        <header className="panel-header">
          <h3>Transcript</h3>
          <div className="panel-actions">
            <button
              type="button"
              className="ghost-button"
              onClick={handleToggleUnredacted}
            >
              {canViewUnredacted
                ? (showUnredacted ? 'Use redacted view' : 'Use unredacted view')
                : 'Unredacted unavailable'}
            </button>
            <button type="button" className="ghost-button" onClick={() => setShowTranscript((prev) => !prev)}>
              {showTranscript ? 'Hide transcript' : 'Show transcript'}
            </button>
          </div>
        </header>

        <p>Role, timestamp, and message content from local telemetry.</p>
        {canViewUnredacted ? (
          <p className="transcript-warning">
            Unredacted mode shows sensitive local content. Do not commit or share captured output.
          </p>
        ) : (
          <p className="state">Unredacted mode is disabled by backend policy.</p>
        )}
        {unredactedNotice ? <p className="state">{unredactedNotice}</p> : null}

        {!showTranscript ? (
          <p className="state">Transcript hidden.</p>
        ) : transcript?.items?.length ? (
          <div className="transcript-list">
            {transcript.items.map((item, index) => (
              <article key={`${item.timestamp}-${index}`} className="transcript-item">
                <header>
                  <span className={'badge badge-' + item.role}>{item.role}</span>
                  <time>{new Date(item.timestamp).toLocaleString()}</time>
                </header>
                <div className="transcript-markdown">
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>
                    {showUnredacted && item.text_unredacted ? item.text_unredacted : item.text_redacted}
                  </ReactMarkdown>
                </div>
              </article>
            ))}
          </div>
        ) : (
          <p className="state">No transcript available for this thread yet.</p>
        )}

        <p className="state">Current mode: {transcriptMode}</p>
      </section>

      <section className="two-col">
        <LineChart
          title="Token Timeline"
          points={timeline.map((item) => ({ bucket: item.date, value: item.tokens_total }))}
          yLabel="Tokens"
          color="#ec4f2f"
        />
        <LineChart
          title="Cost Timeline"
          points={timeline.map((item) => ({ bucket: item.date, value: item.reported_cost_usd || item.estimated_cost_usd }))}
          yLabel="USD"
          color="#0b7f7b"
        />
      </section>

      <section className="panel">
        <header className="panel-header">
          <h3>Timeline Rows</h3>
        </header>
        <table className="data-table">
          <thead>
            <tr>
              <th>Date</th>
              <th>Tokens</th>
              <th>Log Events</th>
              <th>Chat Turns</th>
              <th>Errors</th>
              <th>Estimated</th>
              <th>Reported</th>
              <th>Confidence</th>
              <th>Snapshot</th>
            </tr>
          </thead>
          <tbody>
            {timeline.map((item) => (
              <tr key={item.date}>
                <td>{item.date}</td>
                <td>{formatNumber(item.tokens_total)}</td>
                <td>{item.message_events}</td>
                <td>{item.chat_turn_events}</td>
                <td>{item.error_events}</td>
                <td>{formatUsd(item.estimated_cost_usd)}</td>
                <td>{formatUsd(item.reported_cost_usd)}</td>
                <td><span className={'badge badge-' + item.cost_confidence}>{item.cost_confidence}</span></td>
                <td>{item.pricing_snapshot_id ?? '-'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </main>
  )
}
