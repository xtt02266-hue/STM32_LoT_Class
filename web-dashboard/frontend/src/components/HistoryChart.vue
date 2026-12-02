<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'

const props = defineProps({
  title: { type: String, required: true },
  subtitle: { type: String, default: '' },
  unit: { type: String, default: '' },
  color: { type: String, default: '#45d8ff' },
  data: { type: Array, default: () => [] },
  thresholds: { type: Array, default: () => [] },
  loading: { type: Boolean, default: false },
  rangeLabel: { type: String, default: '' },
})

const chartEl = ref(null)
let chart = null
let observer = null

function rgba(hex, alpha) {
  const value = hex.replace('#', '')
  const r = parseInt(value.slice(0, 2), 16)
  const g = parseInt(value.slice(2, 4), 16)
  const b = parseInt(value.slice(4, 6), 16)
  return `rgba(${r}, ${g}, ${b}, ${alpha})`
}

function pad(value) {
  return String(value).padStart(2, '0')
}

function formatTooltipTime(timestamp) {
  const date = new Date(timestamp)
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`
}

function buildOption() {
  const points = props.data
    .filter((point) => Number.isFinite(point.time) && Number.isFinite(point.value))
    .map((point) => [point.time, point.value])
  const thresholdValues = props.thresholds
    .map((entry) => Number(entry.value))
    .filter((value) => Number.isFinite(value))
  const values = [...points.map((point) => point[1]), ...thresholdValues]
  let min
  let max
  if (values.length) {
    const rawMin = Math.min(...values)
    const rawMax = Math.max(...values)
    const padding = Math.max(0.4, (rawMax - rawMin) * 0.18)
    min = Number((rawMin - padding).toFixed(1))
    max = Number((rawMax + padding).toFixed(1))
  }

  const markLineData = props.thresholds
    .filter((entry) => Number.isFinite(Number(entry.value)))
    .map((entry) => ({
      yAxis: Number(entry.value),
      name: entry.label,
      lineStyle: { color: entry.color || '#ffc15c', type: 'dashed', width: 1, opacity: 0.75 },
      label: {
        show: true,
        position: 'insideEndTop',
        formatter: `${entry.label} ${Number(entry.value).toFixed(1)}${props.unit}`,
        color: entry.color || '#ffc15c',
        fontSize: 9,
        backgroundColor: 'rgba(3, 14, 28, 0.8)',
        padding: [2, 4],
      },
    }))

  return {
    animationDuration: 380,
    animationDurationUpdate: 260,
    grid: { left: 50, right: 24, top: 26, bottom: 34 },
    tooltip: {
      trigger: 'axis',
      backgroundColor: 'rgba(3, 16, 32, 0.96)',
      borderColor: rgba(props.color, 0.42),
      borderWidth: 1,
      padding: [9, 12],
      textStyle: { color: '#dff4ff', fontSize: 11 },
      axisPointer: { type: 'line', lineStyle: { color: rgba(props.color, 0.45), width: 1 } },
      formatter(params) {
        const first = Array.isArray(params) ? params[0] : params
        if (!first) return ''
        return `<div style="color:#7fa8c7;font-size:10px;letter-spacing:.05em">${formatTooltipTime(first.value[0])}</div>
          <div style="margin-top:5px;display:flex;align-items:baseline;gap:6px">
            <span style="width:6px;height:6px;border-radius:50%;background:${props.color};display:inline-block"></span>
            <strong style="font-size:18px;color:#f4fcff;font-family:Bahnschrift,monospace">${Number(first.value[1]).toFixed(1)}</strong>
            <span style="color:${props.color};font-size:11px">${props.unit}</span>
          </div>`
      },
    },
    xAxis: {
      type: 'time',
      boundaryGap: false,
      axisLine: { lineStyle: { color: 'rgba(77, 130, 170, 0.22)' } },
      axisTick: { show: false },
      axisLabel: {
        color: '#6586a4',
        fontSize: 9,
        hideOverlap: true,
        formatter: (value) => {
          const date = new Date(value)
          return `${pad(date.getHours())}:${pad(date.getMinutes())}`
        },
      },
      splitLine: { show: false },
    },
    yAxis: {
      type: 'value',
      min,
      max,
      scale: true,
      name: props.unit,
      nameTextStyle: { color: '#5f819f', fontSize: 9, padding: [0, 0, 4, 0] },
      axisLine: { show: false },
      axisTick: { show: false },
      axisLabel: {
        color: '#6586a4',
        fontSize: 9,
        formatter: (value) => Number(value).toFixed(1),
      },
      splitLine: { lineStyle: { color: 'rgba(66, 130, 175, 0.12)', type: 'dashed' } },
    },
    series: [
      {
        name: props.title,
        type: 'line',
        data: points,
        showSymbol: false,
        smooth: 0.24,
        sampling: 'lttb',
        lineStyle: { color: props.color, width: 2, shadowColor: rgba(props.color, 0.5), shadowBlur: 8 },
        itemStyle: { color: props.color },
        areaStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: rgba(props.color, 0.3) },
            { offset: 0.62, color: rgba(props.color, 0.07) },
            { offset: 1, color: rgba(props.color, 0) },
          ]),
        },
        markLine: {
          silent: true,
          symbol: 'none',
          animation: false,
          data: markLineData,
        },
      },
    ],
  }
}

function render() {
  if (!chart) return
  chart.setOption(buildOption(), true)
}

async function init() {
  await nextTick()
  if (!chartEl.value) return
  chart = echarts.init(chartEl.value, null, { renderer: 'canvas' })
  chart.setOption(buildOption(), true)
  observer = new ResizeObserver(() => chart && chart.resize())
  observer.observe(chartEl.value)
}

onMounted(init)
onBeforeUnmount(() => {
  if (observer) observer.disconnect()
  if (chart) chart.dispose()
})

watch([() => props.data, () => props.thresholds], render, { deep: true })
</script>

<template>
  <div class="chart-wrap">
    <div class="chart-heading">
      <div>
        <p class="chart-kicker">{{ subtitle }}</p>
        <h3>{{ title }}</h3>
      </div>
      <div class="chart-meta">
        <span v-if="rangeLabel">{{ rangeLabel }}</span>
        <span class="chart-points">{{ data.length }} POINTS</span>
      </div>
    </div>

    <div ref="chartEl" class="chart-canvas" role="img" :aria-label="`${title}历史曲线，共 ${data.length} 个数据点`"></div>

    <div v-if="loading" class="chart-empty">
      <span class="chart-spinner" aria-hidden="true"></span>
      正在读取历史数据…
    </div>
    <div v-else-if="!data.length" class="chart-empty">暂无历史数据</div>
  </div>
</template>

<style scoped>
.chart-wrap {
  position: relative;
}

.chart-heading {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
  padding: 0 2px 10px;
}

.chart-kicker {
  margin: 0 0 3px;
  font-family: 'Bahnschrift', monospace;
  font-size: 9px;
  letter-spacing: 0.22em;
  color: #547a99;
  text-transform: uppercase;
}

.chart-heading h3 {
  margin: 0;
  font-size: 15px;
  font-weight: 500;
  letter-spacing: 0.1em;
  color: #d8edfb;
}

.chart-meta {
  display: flex;
  align-items: center;
  gap: 12px;
  font-size: 10px;
  color: #5d809f;
  white-space: nowrap;
}

.chart-points {
  font-family: monospace;
  letter-spacing: 0.08em;
  color: #426785;
}

.chart-canvas {
  width: 100%;
  height: 226px;
}

.chart-empty {
  position: absolute;
  inset: 54px 0 0;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 9px;
  font-size: 12px;
  letter-spacing: 0.08em;
  color: #6385a3;
  background: radial-gradient(circle at center, rgba(5, 22, 42, 0.52), rgba(3, 12, 24, 0.2));
  backdrop-filter: blur(1px);
}

.chart-spinner {
  width: 13px;
  height: 13px;
  border: 1px solid rgba(69, 216, 255, 0.25);
  border-top-color: #45d8ff;
  border-radius: 50%;
  animation: chart-spin 0.9s linear infinite;
}

@keyframes chart-spin {
  to {
    transform: rotate(360deg);
  }
}

@media (max-width: 640px) {
  .chart-canvas {
    height: 190px;
  }

  .chart-meta > span:first-child {
    display: none;
  }
}

@media (prefers-reduced-motion: reduce) {
  .chart-spinner {
    animation: none;
  }
}
</style>
