<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'

const props = defineProps({
  title: { type: String, required: true },
  subtitle: { type: String, default: '' },
  unit: { type: String, default: '' },
  color: { type: String, default: '#63cdbd' },
  rawColor: { type: String, default: '' },
  data: { type: Array, default: () => [] },
  thresholds: { type: Array, default: () => [] },
  loading: { type: Boolean, default: false },
  rangeLabel: { type: String, default: '' },
})

const chartEl = ref(null)
const focusMode = ref(true)
let chart = null
let observer = null

const stats = computed(() => {
  const vals = props.data.map((p) => Number(p?.value)).filter((v) => Number.isFinite(v))
  if (!vals.length) return null
  let min = Infinity
  let max = -Infinity
  let mean = 0
  for (let i = 0; i < vals.length; i++) {
    const v = vals[i]
    if (v < min) min = v
    if (v > max) max = v
    // 增量均值防止超大有限值累加溢出成 Infinity
    mean += (v - mean) / (i + 1)
  }
  return {
    min: min.toFixed(1),
    avg: Number.isFinite(mean) ? mean.toFixed(1) : '—',
    max: max.toFixed(1),
  }
})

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

/* 局部二次加权回归滤波（LOESS）：紧贴真实波峰波谷且顺滑无相位滞后 */
function solveWeightedQuadratic(xs, ys, ws) {
  let s0 = 0
  let s1 = 0
  let s2 = 0
  let s3 = 0
  let s4 = 0
  let t0 = 0
  let t1 = 0
  let t2 = 0
  for (let i = 0; i < xs.length; i++) {
    const w = ws[i]
    const x = xs[i]
    const y = ys[i]
    const x2 = x * x
    s0 += w
    s1 += w * x
    s2 += w * x2
    s3 += w * x2 * x
    s4 += w * x2 * x2
    t0 += w * y
    t1 += w * x * y
    t2 += w * x2 * y
  }
  if (s0 <= 1e-12) return null

  const det =
    s0 * (s2 * s4 - s3 * s3) -
    s1 * (s1 * s4 - s2 * s3) +
    s2 * (s1 * s3 - s2 * s2)

  if (Math.abs(det) < 1e-9 || xs.length < 4) {
    return t0 / s0
  }

  const det0 =
    t0 * (s2 * s4 - s3 * s3) -
    s1 * (t1 * s4 - s3 * t2) +
    s2 * (t1 * s3 - s2 * t2)
  return det0 / det
}

function smoothSegmentLoess(seg, halfWindowMs = 85000) {
  const n = seg.length
  if (n <= 2) return seg.map(([t, v]) => [t, v])

  const out = new Array(n)
  let left = 0
  let right = 0

  for (let i = 0; i < n; i++) {
    const ti = seg[i][0]
    while (left < i && ti - seg[left][0] > halfWindowMs) left++
    while (right + 1 < n && seg[right + 1][0] - ti <= halfWindowMs) right++

    let lo = left
    let hi = right
    while (hi - lo + 1 < Math.min(n, 7)) {
      const canLeft = lo > 0
      const canRight = hi < n - 1
      if (!canLeft && !canRight) break
      if (!canLeft) hi++
      else if (!canRight) lo--
      else if (ti - seg[lo - 1][0] <= seg[hi + 1][0] - ti) lo--
      else hi++
    }

    const maxDist = Math.max(halfWindowMs, ti - seg[lo][0], seg[hi][0] - ti, 1)
    const xs = []
    const ys = []
    const ws = []
    let localMin = Infinity
    let localMax = -Infinity

    for (let j = lo; j <= hi; j++) {
      const dt = (seg[j][0] - ti) / maxDist
      const u = Math.min(1, Math.abs(dt))
      const t3 = 1 - u * u * u
      const w = t3 * t3 * t3 + 1e-4
      const v = seg[j][1]
      xs.push(dt)
      ys.push(v)
      ws.push(w)
      if (v < localMin) localMin = v
      if (v > localMax) localMax = v
    }

    const fit = solveWeightedQuadratic(xs, ys, ws)
    // 严格夹紧在局部实测值 [localMin, localMax] 内，不制造虚假越限或外推过冲
    const clamped =
      fit === null || !Number.isFinite(fit)
        ? seg[i][1]
        : Math.max(localMin, Math.min(localMax, fit))
    out[i] = [ti, Number(clamped.toFixed(2))]
  }

  return out
}

function buildSegmentedSeries(points, halfWindowMs = 85000, gapBreakMs = 120000) {
  if (!points.length) return { raw: [], filtered: [] }

  const segments = []
  let current = [points[0]]
  for (let i = 1; i < points.length; i++) {
    if (points[i][0] - points[i - 1][0] > gapBreakMs) {
      segments.push(current)
      current = [points[i]]
    } else {
      current.push(points[i])
    }
  }
  segments.push(current)

  const raw = []
  const filtered = []
  for (let s = 0; s < segments.length; s++) {
    const seg = segments[s]
    if (s > 0) {
      const prevLast = segments[s - 1][segments[s - 1].length - 1][0]
      const nextFirst = seg[0][0]
      const gapTs = prevLast + Math.floor((nextFirst - prevLast) / 2)
      // 在断更间隔插入 null 断点，防止 ECharts 跨缺测区间强行连线
      raw.push([gapTs, null])
      filtered.push([gapTs, null])
    }
    raw.push(...seg)
    filtered.push(...smoothSegmentLoess(seg, halfWindowMs))
  }
  return { raw, filtered }
}

function safeMinMax(nums, padRatio, minPad) {
  let rawMin = Infinity
  let rawMax = -Infinity
  for (const v of nums) {
    if (v < rawMin) rawMin = v
    if (v > rawMax) rawMax = v
  }
  if (!Number.isFinite(rawMin) || !Number.isFinite(rawMax)) return {}
  const diff = rawMax - rawMin
  if (!Number.isFinite(diff)) return {}
  const padding = Math.max(minPad, diff * padRatio)
  const lo = rawMin - padding
  const hi = rawMax + padding
  if (!Number.isFinite(lo) || !Number.isFinite(hi)) return {}
  return { min: Number(lo.toFixed(1)), max: Number(hi.toFixed(1)) }
}

function buildOption() {
  const points = props.data
    .filter((point) => Number.isFinite(point.time) && Number.isFinite(point.value))
    .map((point) => [point.time, point.value])
  const { raw: rawPlotPoints, filtered: filteredPoints } = buildSegmentedSeries(points)
  const rawStrokeColor = props.rawColor || props.color

  const dataValues = points.map((p) => p[1])
  const validThresholds = props.thresholds
    .map((entry) => ({ ...entry, num: Number(entry.value) }))
    .filter((entry) => Number.isFinite(entry.num))

  let min
  let max
  if (dataValues.length) {
    let dataMin = Infinity
    let dataMax = -Infinity
    for (const v of dataValues) {
      if (v < dataMin) dataMin = v
      if (v > dataMax) dataMax = v
    }
    const rawDiff = dataMax - dataMin
    const dataSpan = Number.isFinite(rawDiff) ? Math.max(0.8, rawDiff) : Infinity

    if (focusMode.value && Number.isFinite(dataSpan)) {
      const margin = Math.max(6, dataSpan * 2.2)
      const nearby = validThresholds
        .map((t) => t.num)
        .filter((v) => v >= dataMin - margin && v <= dataMax + margin)
      const bounds = safeMinMax([...dataValues, ...nearby], 0.22, 0.6)
      min = bounds.min
      max = bounds.max
    } else {
      const bounds = safeMinMax([...dataValues, ...validThresholds.map((t) => t.num)], 0.14, 0.8)
      min = bounds.min
      max = bounds.max
    }
  } else if (validThresholds.length) {
    const bounds = safeMinMax(validThresholds.map((t) => t.num), 0.16, 1)
    min = bounds.min
    max = bounds.max
  }

  const visibleThresholds = validThresholds.filter(
    (entry) => min === undefined || max === undefined || (entry.num >= min && entry.num <= max),
  )

  // 合并数值相同的上下限标签，避免重合遮挡
  const groupedThresholds = new Map()
  for (const entry of visibleThresholds) {
    const key = entry.num.toFixed(1)
    const prev = groupedThresholds.get(key)
    if (prev) {
      if (!prev.labels.includes(entry.label)) prev.labels.push(entry.label)
      prev.hasUpper = prev.hasUpper || entry.label === '上限'
    } else {
      groupedThresholds.set(key, {
        num: entry.num,
        labels: [entry.label],
        hasUpper: entry.label === '上限',
      })
    }
  }

  const markLineData = [...groupedThresholds.values()].map((entry) => {
    const combinedLabel = entry.labels.length > 1 ? '上下限' : entry.labels[0]
    return {
      yAxis: entry.num,
      name: combinedLabel,
      lineStyle: {
        color: entry.hasUpper ? '#c76363' : '#6ea8a1',
        type: [4, 4],
        width: 1.1,
        opacity: 0.65,
      },
      label: {
        show: true,
        position: 'insideEndTop',
        formatter: `${combinedLabel} ${entry.num.toFixed(1)}${props.unit}`,
        color: entry.hasUpper ? '#d9a0a0' : '#a4cbc6',
        fontSize: 10,
        fontWeight: 600,
        fontFamily: 'JetBrains Mono, Consolas, monospace',
        backgroundColor: '#111316',
        borderColor: entry.hasUpper ? 'rgba(199, 99, 99, 0.42)' : 'rgba(110, 168, 161, 0.4)',
        borderWidth: 1,
        borderRadius: 0,
        padding: [3, 6],
      },
    }
  })

  const markAreaData = []
  if (min !== undefined && max !== undefined) {
    for (const entry of visibleThresholds) {
      if (entry.label === '上限' && entry.num < max) {
        markAreaData.push([
          { yAxis: entry.num, itemStyle: { color: 'rgba(199, 99, 99, 0.06)' } },
          { yAxis: max },
        ])
      }
      if (entry.label === '下限' && entry.num > min) {
        markAreaData.push([
          { yAxis: min, itemStyle: { color: 'rgba(110, 168, 161, 0.055)' } },
          { yAxis: entry.num },
        ])
      }
    }
  }

  // 最新采样菱形锚点严格使用真实原始末点，不把平滑值误标为最新实测值
  const latestPoint = points.length ? [points[points.length - 1]] : []
  const reduceMotion =
    typeof window !== 'undefined' &&
    typeof window.matchMedia === 'function' &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches

  return {
    animation: !reduceMotion,
    animationDuration: reduceMotion ? 0 : 320,
    animationEasing: 'cubicOut',
    animationDurationUpdate: reduceMotion ? 0 : 200,
    grid: { left: 48, right: 16, top: 28, bottom: 26 },
    tooltip: {
      trigger: 'axis',
      backgroundColor: '#0e1013',
      borderColor: '#2a2f36',
      borderWidth: 1,
      borderRadius: 0,
      padding: [9, 12],
      extraCssText: 'border-left: 3px solid #bdd13b; box-shadow: 0 10px 26px rgba(0,0,0,0.45);',
      textStyle: { color: '#ecebe6', fontSize: 12 },
      axisPointer: {
        type: 'line',
        lineStyle: { color: 'rgba(236, 235, 230, 0.32)', width: 1, type: 'dashed' },
      },
      formatter(params) {
        const list = Array.isArray(params) ? params : [params]
        const filtered = list.find((item) => item?.seriesName === '滤波趋势')
        const raw = list.find((item) => item?.seriesName === '原始读数')
        const anchor = filtered || raw || list[0]
        if (!anchor || !Array.isArray(anchor.value)) return ''
        const rows = []
        if (filtered && Array.isArray(filtered.value) && filtered.value[1] !== null && Number.isFinite(Number(filtered.value[1]))) {
          rows.push(`<div style="margin-top:5px;display:flex;align-items:baseline;justify-content:space-between;gap:14px">
            <span style="display:inline-flex;align-items:center;gap:6px;color:#989fa1;font-size:11px">
              <span style="width:10px;height:2px;background:${props.color};display:inline-block"></span>滤波
            </span>
            <span style="font-family:Bahnschrift,Segoe UI,sans-serif">
              <strong style="font-size:17px;font-weight:700;color:#ecebe6">${Number(filtered.value[1]).toFixed(1)}</strong>
              <span style="color:#989fa1;font-size:11px;margin-left:3px">${props.unit}</span>
            </span>
          </div>`)
        }
        if (raw && Array.isArray(raw.value) && raw.value[1] !== null && Number.isFinite(Number(raw.value[1]))) {
          rows.push(`<div style="margin-top:3px;display:flex;align-items:baseline;justify-content:space-between;gap:14px">
            <span style="display:inline-flex;align-items:center;gap:6px;color:#aab4b4;font-size:11px">
              <span style="width:10px;height:1px;background:#aab4b4;display:inline-block"></span>原始
            </span>
            <span style="font-family:JetBrains Mono,Consolas,monospace;font-size:12px;color:#d6dae2">
              ${Number(raw.value[1]).toFixed(1)} ${props.unit}
            </span>
          </div>`)
        }
        if (!rows.length) return ''
        return `<div style="color:#aab4b4;font-size:10px;font-family:JetBrains Mono,Consolas,monospace;letter-spacing:.04em">${formatTooltipTime(anchor.value[0])}</div>${rows.join('')}`
      },
    },
    xAxis: {
      type: 'time',
      boundaryGap: false,
      axisLine: { lineStyle: { color: '#687374' } },
      axisTick: { show: true, length: 4, lineStyle: { color: '#687374' } },
      axisLabel: {
        color: '#aab4b4',
        fontSize: 10,
        fontFamily: 'JetBrains Mono, Consolas, monospace',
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
      splitNumber: 4,
      name: props.unit,
      nameGap: 10,
      nameTextStyle: {
        color: '#b7bfbe',
        fontSize: 10,
        fontWeight: 600,
        fontFamily: 'JetBrains Mono, Consolas, monospace',
        align: 'right',
        padding: [0, 4, 0, 0],
      },
      axisLine: { show: false },
      axisTick: { show: false },
      axisLabel: {
        color: '#aab4b4',
        fontSize: 10,
        fontFamily: 'JetBrains Mono, Consolas, monospace',
        formatter: (value) => Number(value).toFixed(1),
      },
      splitLine: {
        lineStyle: { color: 'rgba(183, 191, 190, 0.2)', type: 'dashed' },
      },
    },
    series: [
      {
        name: '原始读数',
        type: 'line',
        data: rawPlotPoints,
        connectNulls: false,
        showSymbol: false,
        smooth: false,
        silent: false,
        lineStyle: {
          width: 1.2,
          color: rgba(rawStrokeColor, 0.34),
        },
        itemStyle: {
          color: rgba(rawStrokeColor, 0.5),
        },
        emphasis: {
          disabled: true,
        },
        z: 2,
      },
      {
        name: '滤波趋势',
        type: 'line',
        data: filteredPoints,
        connectNulls: false,
        showSymbol: false,
        symbol: 'rect',
        symbolSize: 6,
        smooth: 0.42,
        lineStyle: {
          width: 2.5,
          cap: 'butt',
          color: props.color,
        },
        itemStyle: {
          color: '#111317',
          borderColor: props.color,
          borderWidth: 2,
        },
        areaStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: rgba(props.color, 0.14) },
            { offset: 0.78, color: rgba(props.color, 0.02) },
            { offset: 1, color: rgba(props.color, 0) },
          ]),
        },
        markLine: {
          silent: true,
          symbol: 'none',
          animation: false,
          data: markLineData,
        },
        markArea: {
          silent: true,
          animation: false,
          data: markAreaData,
        },
        z: 4,
      },
      {
        name: '最新采样',
        type: 'scatter',
        coordinateSystem: 'cartesian2d',
        data: latestPoint,
        symbol: 'diamond',
        symbolSize: 8,
        itemStyle: {
          color: '#ecebe6',
          borderColor: props.color,
          borderWidth: 2,
        },
        tooltip: { show: false },
        z: 6,
      },
    ],
  }
}

function render() {
  if (!chart) return
  chart.setOption(buildOption(), true)
}

function toggleFocusMode() {
  focusMode.value = !focusMode.value
  render()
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

watch([() => props.data, () => props.thresholds, () => props.color], render, { deep: true })
</script>

<template>
  <div class="chart-wrap">
    <div class="chart-heading">
      <div class="chart-title-line">
        <span class="chart-swatch" :style="{ background: color }" aria-hidden="true"></span>
        <h3>{{ title }}</h3>
        <span v-if="subtitle" class="chart-sub">// {{ subtitle }}</span>
        <span v-if="rangeLabel" class="chart-range">{{ rangeLabel }}</span>
        <span class="chart-legend" aria-hidden="true">
          <span><i class="lg-filtered" :style="{ background: color }"></i>滤波</span>
          <span><i class="lg-raw" :style="{ background: rawColor || color }"></i>原始</span>
        </span>
      </div>

      <div class="chart-controls">
        <div v-if="stats" class="chart-stats" aria-label="区间统计">
          <span><em>MIN</em> {{ stats.min }}</span>
          <span><em>AVG</em> {{ stats.avg }}</span>
          <span><em>MAX</em> {{ stats.max }}</span>
        </div>
        <button
          type="button"
          class="scale-toggle"
          :class="{ active: !focusMode }"
          :aria-pressed="!focusMode"
          :title="focusMode ? '当前聚焦曲线波动，点击显示全部阈值范围' : '当前显示全部阈值范围，点击聚焦波动'"
          @click="toggleFocusMode"
        >
          {{ focusMode ? '聚焦波动' : '含全部阈值' }}
        </button>
        <span class="chart-points">{{ data.length }} PTS</span>
      </div>
    </div>

    <div class="chart-stage">
      <div
        ref="chartEl"
        class="chart-canvas"
        role="img"
        :aria-label="`${title}历史曲线，共 ${data.length} 个数据点`"
      ></div>

      <div v-if="loading" class="chart-empty">
        <span class="chart-spinner" aria-hidden="true"></span>
        正在读取历史数据…
      </div>
      <div v-else-if="!data.length" class="chart-empty">暂无历史数据</div>
    </div>
  </div>
</template>

<style scoped>
.chart-wrap {
  position: relative;
  display: flex;
  flex-direction: column;
  flex: 1 1 auto;
  height: 100%;
  min-height: 0;
}

.chart-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px 12px;
  flex-wrap: wrap;
  padding-bottom: 8px;
  border-bottom: 1px solid var(--border-frame);
  margin-bottom: 8px;
}

.chart-title-line {
  display: flex;
  align-items: center;
  gap: 8px;
}

.chart-swatch {
  width: 8px;
  height: 8px;
  margin-inline: 3px;
  transform: skewX(-45deg);
}

.chart-heading h3 {
  margin: 0;
  font-size: 14px;
  font-weight: 700;
  color: var(--ink-black);
}

.chart-sub {
  font-family: var(--font-mono);
  font-size: 10px;
  letter-spacing: 0.08em;
  color: var(--ink-muted);
}

.chart-range {
  padding: 2px 6px;
  background: var(--bg-hover);
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 600;
  color: var(--ink-secondary);
}

.chart-legend {
  display: inline-flex;
  align-items: center;
  gap: 9px;
  margin-left: 4px;
  padding-left: 10px;
  border-left: 1px solid var(--border-subtle);
  font-size: 10px;
  font-weight: 600;
  color: var(--ink-secondary);
}

.chart-legend > span {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.lg-filtered {
  width: 12px;
  height: 2.5px;
}

.lg-raw {
  width: 12px;
  height: 1.2px;
  opacity: 0.45;
}

.chart-controls {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.chart-stats {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  padding: 3px 9px;
  background: var(--bg-surface-soft);
  border: 1px solid var(--border-subtle);
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 600;
  color: var(--ink-black);
  font-variant-numeric: tabular-nums;
}

.chart-stats em {
  font-style: normal;
  color: var(--ink-muted);
  margin-right: 3px;
  font-size: 9px;
  letter-spacing: 0.06em;
}

.scale-toggle {
  height: 26px;
  padding: 0 10px;
  border: 1px solid var(--border-default);
  background: var(--bg-surface);
  color: var(--ink-dark);
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.16s ease, color 0.16s ease, border-color 0.16s ease;
}

.scale-toggle:hover {
  border-color: var(--ink-black);
  background: var(--bg-hover);
}

.scale-toggle.active {
  border-color: var(--terra-lime-line);
  background: var(--terra-lime-soft);
  color: var(--terra-lime);
}

.chart-points {
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 600;
  color: var(--ink-muted);
}

.chart-stage {
  position: relative;
  flex: 1 1 auto;
  min-height: 210px;
  display: flex;
  border: 1px solid var(--border-subtle);
  background: var(--bg-inset);
}

.chart-canvas {
  width: 100%;
  height: 100%;
  min-height: 210px;
  flex: 1 1 auto;
}

.chart-empty {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  font-size: 12px;
  font-weight: 600;
  color: var(--ink-secondary);
  background: rgb(14 16 19 / 90%);
}

.chart-spinner {
  width: 13px;
  height: 13px;
  border: 2px solid var(--border-default);
  border-top-color: var(--ink-black);
  border-radius: 50%;
  animation: chart-spin 0.8s linear infinite;
}

@keyframes chart-spin {
  to {
    transform: rotate(360deg);
  }
}

@media (max-width: 640px) {
  .chart-stage,
  .chart-canvas {
    min-height: 196px;
    height: 196px;
  }

  .chart-sub,
  .chart-range,
  .chart-points {
    display: none;
  }

  .chart-title-line {
    flex-wrap: wrap;
  }

  .chart-stats {
    gap: 8px;
    font-size: 10px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .chart-spinner {
    animation: none;
  }
}
</style>
