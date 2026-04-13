import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'

type SilentThreadsContextValue = {
  includeSilent: boolean
  setIncludeSilent: (next: boolean) => void
}

const SilentThreadsContext = createContext<SilentThreadsContextValue | undefined>(undefined)

const STORAGE_KEY = 'codex.include_silent_threads'

function readStoredPreference(): boolean {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY)
    if (raw === null) return true
    return raw === 'true'
  } catch {
    return true
  }
}

export function SilentThreadsProvider({ children }: { children: ReactNode }) {
  const [includeSilent, setIncludeSilent] = useState(readStoredPreference)

  useEffect(() => {
    try {
      window.localStorage.setItem(STORAGE_KEY, String(includeSilent))
    } catch {
      // Ignore storage failures (private mode, etc.).
    }
  }, [includeSilent])

  const value = useMemo(() => ({ includeSilent, setIncludeSilent }), [includeSilent])

  return (
    <SilentThreadsContext.Provider value={value}>
      {children}
    </SilentThreadsContext.Provider>
  )
}

export function useSilentThreads() {
  const ctx = useContext(SilentThreadsContext)
  if (!ctx) throw new Error('useSilentThreads must be used within SilentThreadsProvider')
  return ctx
}
