import type { TimeseriesPoint } from '../types'

type SparklineChartProps = {
  points: TimeseriesPoint[]
  color: string
}

export function SparklineChart({ points, color }: SparklineChartProps) {
  const width = 140
  const height = 42
  const padding = 4
  const values = points.map((p) => p.value ?? 0)

  if (!values.length) {
    return <div className="sparkline-frame sparkline-empty" />
  }

  let min = Math.min(...values)
  let max = Math.max(...values)
  if (min === max) {
    min -= 1
    max += 1
  }

  const xStep = values.length > 1 ? (width - padding * 2) / (values.length - 1) : 0
  const pointsXY = values.map((value, index) => {
    const x = padding + index * xStep
    const y = height - padding - ((value - min) / (max - min)) * (height - padding * 2)
    return { x, y }
  })

  const linePath = pointsXY.map((point, index) => `${index === 0 ? 'M' : 'L'}${point.x},${point.y}`).join(' ')
  const areaPath = pointsXY.length > 1
    ? `${linePath} L${pointsXY[pointsXY.length - 1].x},${height - padding} L${pointsXY[0].x},${height - padding} Z`
    : ''

  return (
    <div className="sparkline-frame">
      <svg className="sparkline-chart" viewBox={`0 0 ${width} ${height}`} width={width} height={height} role="img">
        {areaPath ? <path d={areaPath} fill={color} opacity={0.2} /> : null}
        {pointsXY.length > 1 ? (
          <path d={linePath} fill="none" stroke={color} strokeWidth={2} />
        ) : (
          <circle cx={pointsXY[0].x} cy={pointsXY[0].y} r={3} fill={color} />
        )}
      </svg>
    </div>
  )
}
