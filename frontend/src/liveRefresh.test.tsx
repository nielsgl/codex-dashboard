import { render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useLiveRefresh } from './liveRefresh'

class MockWebSocket {
  static instances: MockWebSocket[] = []

  onopen: (() => void) | null = null
  onclose: (() => void) | null = null
  onerror: (() => void) | null = null
  onmessage: ((event: { data: string }) => void) | null = null
  url: string

  constructor(url: string) {
    this.url = url
    MockWebSocket.instances.push(this)
    setTimeout(() => this.onopen?.(), 0)
  }

  close() {
    this.onclose?.()
  }

  emit(payload: unknown) {
    this.onmessage?.({ data: JSON.stringify(payload) })
  }
}

function Harness() {
  const state = useLiveRefresh()
  return (
    <div>
      <span data-testid="connection">{state.connection}</span>
      <span data-testid="last-refresh">{state.lastRefreshAt ?? ''}</span>
    </div>
  )
}

describe('useLiveRefresh', () => {
  beforeEach(() => {
    MockWebSocket.instances = []
    vi.stubGlobal('WebSocket', MockWebSocket)
  })

  it('invalidates queries on refresh_completed events', async () => {
    const queryClient = new QueryClient()
    const invalidateSpy = vi.spyOn(queryClient, 'invalidateQueries')

    render(
      <QueryClientProvider client={queryClient}>
        <Harness />
      </QueryClientProvider>,
    )

    await waitFor(() => {
      expect(screen.getByTestId('connection').textContent).toBe('connected')
    })

    const socket = MockWebSocket.instances[0]
    socket.emit({ event_type: 'refresh_completed', status: 'success', timestamp: '2026-04-23T12:00:00Z' })

    await waitFor(() => {
      expect(invalidateSpy).toHaveBeenCalled()
    })
    expect(screen.getByTestId('last-refresh').textContent).toContain('2026-04-23T12:00:00Z')
  })
})
