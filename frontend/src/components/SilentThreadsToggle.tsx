import { useSilentThreads } from '../state/silentThreads'

type SilentThreadsToggleProps = {
  compact?: boolean
}

export function SilentThreadsToggle({ compact }: SilentThreadsToggleProps) {
  const { includeSilent, setIncludeSilent } = useSilentThreads()

  return (
    <label className={compact ? 'silent-toggle compact' : 'silent-toggle'}>
      <span>Include silent threads</span>
      <input
        type="checkbox"
        checked={includeSilent}
        onChange={(event) => setIncludeSilent(event.target.checked)}
      />
    </label>
  )
}
