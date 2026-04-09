import type { ReactNode } from 'react'

export function MetricCard(props: { label: string; value: string; hint?: string; accent?: boolean; icon?: ReactNode }) {
  return (
    <article className={'metric-card' + (props.accent ? ' metric-card-accent' : '')}>
      <div className="metric-head">
        <span>{props.label}</span>
        {props.icon ? <span className="metric-icon">{props.icon}</span> : null}
      </div>
      <strong>{props.value}</strong>
      {props.hint ? <p>{props.hint}</p> : null}
    </article>
  )
}
