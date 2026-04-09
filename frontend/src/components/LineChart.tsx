import ReactECharts from 'echarts-for-react'

import type { TimeseriesPoint } from '../types'

export function LineChart(props: { title: string; points: TimeseriesPoint[]; yLabel: string; color?: string }) {
  const color = props.color ?? '#ef6a39'

  return (
    <section className="panel chart-panel">
      <header className="panel-header">
        <h3>{props.title}</h3>
      </header>
      <ReactECharts
        style={{ height: 320 }}
        option={{
          animationDuration: 400,
          color: [color],
          grid: { left: 30, right: 20, top: 24, bottom: 56 },
          tooltip: { trigger: 'axis' },
          xAxis: {
            type: 'category',
            data: props.points.map((p) => p.bucket.slice(0, 10)),
            axisLabel: { color: '#5d473e' },
          },
          yAxis: {
            type: 'value',
            name: props.yLabel,
            nameTextStyle: { color: '#5d473e' },
            axisLabel: { color: '#5d473e' },
            splitLine: { lineStyle: { color: '#efdccf' } },
          },
          dataZoom: [
            { type: 'inside' },
            { type: 'slider', height: 24, bottom: 10 },
          ],
          series: [
            {
              type: 'line',
              smooth: true,
              areaStyle: { opacity: 0.12 },
              lineStyle: { width: 3 },
              symbol: 'none',
              data: props.points.map((p) => Number(p.value.toFixed(4))),
            },
          ],
        }}
      />
    </section>
  )
}
