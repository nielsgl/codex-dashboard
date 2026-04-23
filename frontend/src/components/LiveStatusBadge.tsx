import type { LiveConnectionState } from '../liveRefresh'

type Props = {
  connection: LiveConnectionState
  lastRefreshAt: string | null
}

function formatLastRefresh(value: string | null) {
  if (!value) return 'n/a'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleTimeString()
}

export function LiveStatusBadge({ connection, lastRefreshAt }: Props) {
  const label =
    connection === 'connected'
      ? 'connected'
      : connection === 'reconnecting'
        ? 'reconnecting'
        : connection === 'connecting'
          ? 'connecting'
          : 'offline'

  return (
    <div className={`live-status live-status-${connection}`} role="status" aria-live="polite">
      <span>Live: {label}</span>
      <span>Last refresh: {formatLastRefresh(lastRefreshAt)}</span>
    </div>
  )
}
