import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'

import { api } from '../api'
import { LineChart } from '../components/LineChart'

function formatRate(value: number | null) {
  if (value === null) return '-'
  return `$${value.toFixed(3)}`
}

export function PricingPage() {
  const [selectedModel, setSelectedModel] = useState('gpt-5.3-codex')
  const [selectedSnapshotId, setSelectedSnapshotId] = useState<string | null>(null)

  const snapshotsQuery = useQuery({
    queryKey: ['pricing-snapshots'],
    queryFn: api.pricingSnapshots,
  })

  const snapshots = snapshotsQuery.data?.items ?? []

  const modelsQuery = useQuery({
    queryKey: ['pricing-snapshot-models', selectedSnapshotId],
    queryFn: () => api.pricingSnapshotModels(selectedSnapshotId ?? ''),
    enabled: Boolean(selectedSnapshotId),
  })

  const timelineQuery = useQuery({
    queryKey: ['pricing-model-timeline', selectedModel],
    queryFn: () => api.pricingModelTimeline(selectedModel),
    enabled: Boolean(selectedModel),
  })

  const modelOptions = useMemo(() => {
    const set = new Set<string>()
    snapshots.forEach((snapshot) => {
      if (snapshot.model_count > 0) {
        set.add('gpt-5.3-codex')
        set.add('gpt-5.2-codex')
        set.add('gpt-5.4')
      }
    })
    return Array.from(set).sort((a, b) => a.localeCompare(b))
  }, [snapshots])

  const inputPoints = (timelineQuery.data?.items ?? []).map((item) => ({ bucket: item.captured_at.slice(0, 19), value: item.input_per_1m ?? 0 }))
  const cachedPoints = (timelineQuery.data?.items ?? []).map((item) => ({ bucket: item.captured_at.slice(0, 19), value: item.cached_input_per_1m ?? 0 }))
  const outputPoints = (timelineQuery.data?.items ?? []).map((item) => ({ bucket: item.captured_at.slice(0, 19), value: item.output_per_1m ?? 0 }))

  return (
    <main className="dashboard-shell">
      <header className="topbar compact">
        <div>
          <h1>Pricing History</h1>
          <p>Track snapshot changes and model rates used for historical cost attribution.</p>
        </div>
        <p><Link to="/">Back to overview</Link></p>
      </header>

      <section className="panel">
        <header className="panel-header row-between">
          <h3>Snapshots</h3>
          <span className="state">{snapshots.length} snapshots</span>
        </header>
        <table className="data-table">
          <thead>
            <tr>
              <th>Snapshot</th>
              <th>Captured</th>
              <th>Effective</th>
              <th>Source</th>
              <th>Models</th>
            </tr>
          </thead>
          <tbody>
            {snapshots.map((snapshot) => (
              <tr key={snapshot.pricing_snapshot_id}>
                <td>
                  <button type="button" className="linkish-button" onClick={() => setSelectedSnapshotId(snapshot.pricing_snapshot_id)}>
                    {snapshot.pricing_snapshot_id}
                  </button>
                  <small>{snapshot.source_url}</small>
                </td>
                <td>{snapshot.captured_at}</td>
                <td>{snapshot.effective_from ?? '-'} → {snapshot.effective_to ?? 'open'}</td>
                <td>
                  <span className={'badge ' + (snapshot.source_status === 'live' ? 'badge-reported' : 'badge-estimated')}>
                    {snapshot.source_status}
                  </span>
                </td>
                <td>{snapshot.model_count}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="panel">
        <header className="panel-header row-between">
          <h3>Model Rate Timeline</h3>
          <label>
            Model
            <select value={selectedModel} onChange={(e) => setSelectedModel(e.target.value)}>
              {modelOptions.map((model) => (
                <option key={model} value={model}>{model}</option>
              ))}
            </select>
          </label>
        </header>

        <section className="two-col">
          <LineChart title="Input Rate ($/1M)" points={inputPoints} yLabel="USD" color="#dd4f27" />
          <LineChart title="Cached Input Rate ($/1M)" points={cachedPoints} yLabel="USD" color="#1f7a6b" />
          <LineChart title="Output Rate ($/1M)" points={outputPoints} yLabel="USD" color="#5068a5" />
        </section>

        <table className="data-table">
          <thead>
            <tr>
              <th>Captured</th>
              <th>Input</th>
              <th>Cached</th>
              <th>Output</th>
              <th>Source</th>
            </tr>
          </thead>
          <tbody>
            {(timelineQuery.data?.items ?? []).map((row) => (
              <tr key={row.pricing_snapshot_id}>
                <td>{row.captured_at}</td>
                <td>{formatRate(row.input_per_1m)}</td>
                <td>{formatRate(row.cached_input_per_1m)}</td>
                <td>{formatRate(row.output_per_1m)}</td>
                <td>{row.source_status}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      {selectedSnapshotId ? (
        <section className="panel">
          <header className="panel-header">
            <h3>Snapshot Detail: {selectedSnapshotId}</h3>
          </header>
          <table className="data-table">
            <thead>
              <tr>
                <th>Model</th>
                <th>Input</th>
                <th>Cached</th>
                <th>Output</th>
                <th>Notes</th>
              </tr>
            </thead>
            <tbody>
              {(modelsQuery.data?.items ?? []).map((item) => (
                <tr key={item.model}>
                  <td>{item.model}</td>
                  <td>{formatRate(item.input_per_1m)}</td>
                  <td>{formatRate(item.cached_input_per_1m)}</td>
                  <td>{formatRate(item.output_per_1m)}</td>
                  <td>{item.notes || '-'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      ) : null}
    </main>
  )
}
