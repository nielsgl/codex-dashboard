import { useEffect, useMemo, useRef, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'

import { API_BASE } from './api'

export type LiveConnectionState = 'connecting' | 'connected' | 'reconnecting' | 'offline'

type RefreshEvent = {
  event_type?: string
  timestamp?: string
  status?: string
}

type LiveRefreshState = {
  connection: LiveConnectionState
  lastRefreshAt: string | null
}

const RECONNECT_BASE_MS = 800
const RECONNECT_MAX_MS = 15_000

function toWebsocketUrl(baseUrl: string) {
  const url = new URL(baseUrl)
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:'
  url.pathname = '/api/events/ws'
  url.search = ''
  return url.toString()
}

async function invalidateLiveQueries(
  invalidateQueries: (args: Parameters<ReturnType<typeof useQueryClient>['invalidateQueries']>[0]) => Promise<unknown>,
) {
  await invalidateQueries({
    predicate: (query) => {
      const head = query.queryKey[0]
      if (typeof head !== 'string') return false
      return (
        head === 'kpis' ||
        head === 'projects' ||
        head === 'project-threads' ||
        head === 'project-worktrees' ||
        head === 'all-threads' ||
        head === 'search-messages' ||
        head === 'thread-detail' ||
        head.startsWith('series-') ||
        head.startsWith('pricing-')
      )
    },
  })
}

export function useLiveRefresh() {
  const queryClient = useQueryClient()
  const [connection, setConnection] = useState<LiveConnectionState>('connecting')
  const [lastRefreshAt, setLastRefreshAt] = useState<string | null>(null)
  const retryCountRef = useRef(0)

  useEffect(() => {
    if (typeof WebSocket === 'undefined') {
      setConnection('offline')
      return () => undefined
    }

    let closed = false
    let socket: WebSocket | null = null
    let reconnectTimer: number | null = null

    const connect = () => {
      if (closed) return
      setConnection(retryCountRef.current === 0 ? 'connecting' : 'reconnecting')

      socket = new WebSocket(toWebsocketUrl(API_BASE))

      socket.onopen = () => {
        retryCountRef.current = 0
        setConnection('connected')
      }

      socket.onmessage = (message) => {
        let payload: RefreshEvent
        try {
          payload = JSON.parse(message.data as string) as RefreshEvent
        } catch {
          return
        }
        if (payload.event_type === 'refresh_completed' && payload.status === 'success') {
          setLastRefreshAt(payload.timestamp ?? new Date().toISOString())
          void invalidateLiveQueries(queryClient.invalidateQueries.bind(queryClient))
        }
      }

      socket.onclose = () => {
        if (closed) return
        setConnection('offline')
        retryCountRef.current += 1
        const waitMs = Math.min(RECONNECT_MAX_MS, RECONNECT_BASE_MS * 2 ** (retryCountRef.current - 1))
        reconnectTimer = window.setTimeout(connect, waitMs)
      }

      socket.onerror = () => {
        socket?.close()
      }
    }

    connect()

    return () => {
      closed = true
      if (reconnectTimer !== null) {
        window.clearTimeout(reconnectTimer)
      }
      socket?.close()
    }
  }, [queryClient])

  return useMemo<LiveRefreshState>(
    () => ({
      connection,
      lastRefreshAt,
    }),
    [connection, lastRefreshAt],
  )
}

export async function invalidateDashboardQueries(queryClient: ReturnType<typeof useQueryClient>) {
  await invalidateLiveQueries(queryClient.invalidateQueries.bind(queryClient))
}
