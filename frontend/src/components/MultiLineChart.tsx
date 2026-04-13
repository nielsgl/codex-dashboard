import ReactECharts from 'echarts-for-react'

import type { TimeseriesPoint } from '../types'

type SeriesLine = {
  name: string
  points: TimeseriesPoint[]
  color: string
  emphasis?: boolean
}

export function MultiLineChart(props: { title: string; series: SeriesLine[]; yLabel: string; stacked?: boolean; variant?: 'line' | 'bar' }) {
  const labels = Array.from(
    new Set(props.series.flatMap((serie) => serie.points.map((p) => p.bucket.slice(0, 10)))),
  ).sort()
  const isBar = props.variant === 'bar'
  const showZoom = !isBar && labels.length > 12

  return (
    <section className="panel chart-panel">
      <header className="panel-header">
        <h3>{props.title}</h3>
      </header>
      <ReactECharts
        style={{ height: 320 }}
        option={{
          animationDuration: 400,
          color: props.series.map((serie) => serie.color),
          grid: { left: 30, right: 20, top: 48, bottom: 56 },
          tooltip: { trigger: 'axis' },
          legend: {
            type: 'scroll',
            top: 8,
            textStyle: { color: '#5d473e' },
          },
          xAxis: {
            type: 'category',
            data: labels,
            axisLabel: { color: '#5d473e' },
          },
          yAxis: {
            type: 'value',
            name: props.yLabel,
            nameTextStyle: { color: '#5d473e' },
            axisLabel: { color: '#5d473e' },
            splitLine: { lineStyle: { color: '#efdccf' } },
          },
          dataZoom: showZoom
            ? [{ type: 'inside' }, { type: 'slider', height: 24, bottom: 10 }]
            : [],
          series: props.series.map((serie) => ({
            name: serie.name,
            type: isBar ? 'bar' : 'line',
            smooth: true,
            stack: props.stacked && !serie.emphasis ? 'worktrees' : undefined,
            areaStyle: !isBar && props.stacked && !serie.emphasis ? { opacity: 0.22 } : undefined,
            lineStyle: { width: serie.emphasis ? 3 : 2 },
            symbol: isBar ? 'none' : 'circle',
            showSymbol: !isBar,
            symbolSize: 6,
            barMaxWidth: isBar ? 32 : undefined,
            data: labels.map((label) => {
              const point = serie.points.find((p) => p.bucket.slice(0, 10) === label)
              return Number((point?.value ?? 0).toFixed(4))
            }),
          })),
        }}
      />
    </section>
  )
}
