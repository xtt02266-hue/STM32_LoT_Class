<script setup>
import { computed } from 'vue'

const props = defineProps({
  title: { type: String, required: true },
  code: { type: String, default: '' },
  value: { type: Number, default: null },
  unit: { type: String, default: '' },
  time: { type: Number, default: null },
  stale: { type: Boolean, default: false },
  hint: { type: String, default: '' },
  accent: { type: String, default: 'temp' },
  historyCount: { type: Number, default: 0 },
  minThreshold: { type: Number, default: null },
  maxThreshold: { type: Number, default: null },
  scaleMin: { type: Number, default: 0 },
  scaleMax: { type: Number, default: 100 },
  delta: { type: Number, default: null },
})

const available = computed(() => typeof props.value === 'number' && Number.isFinite(props.value))
const display = computed(() => (available.value ? props.value.toFixed(1) : '—'))
const channelNo = computed(() => (props.accent === 'temp' ? '01' : '02'))

function clamp01(ratio) {
  return Math.max(0, Math.min(1, ratio))
}

function toRatio(val) {
  if (typeof val !== 'number' || !Number.isFinite(val)) return null
  const span = props.scaleMax - props.scaleMin
  if (span <= 0) return 0
  return clamp01((val - props.scaleMin) / span)
}

const valueRatio = computed(() => (available.value ? toRatio(props.value) : 0))
const minRatio = computed(() => toRatio(props.minThreshold))
const maxRatio = computed(() => toRatio(props.maxThreshold))

const alertState = computed(() => {
  if (!available.value) return 'empty'
  if (props.stale) return 'stale'
  if (props.maxThreshold !== null && props.value > props.maxThreshold) return 'high'
  if (props.minThreshold !== null && props.value < props.minThreshold) return 'low'
  if (props.minThreshold === null || props.maxThreshold === null) return 'unknown'
  return 'normal'
})

const thresholdDistance = computed(() => {
  const edge =
    alertState.value === 'high'
      ? props.maxThreshold
      : alertState.value === 'low'
        ? props.minThreshold
        : null
  return edge === null ? '' : Math.abs(props.value - edge).toFixed(1)
})

const statusMeta = computed(() => {
  switch (alertState.value) {
    case 'high':
      return { label: '高于上限', tag: 'OVER', tone: 'alert' }
    case 'low':
      return { label: '低于下限', tag: 'UNDER', tone: 'alert' }
    case 'stale':
      return { label: '数据陈旧', tag: 'STALE', tone: 'warn' }
    case 'unknown':
      return { label: '待定区间', tag: 'SYNC', tone: 'idle' }
    case 'empty':
      return { label: '等待上报', tag: 'WAIT', tone: 'idle' }
    default:
      return { label: '区间正常', tag: 'NORM', tone: 'ok' }
  }
})

const deltaInfo = computed(() => {
  if (typeof props.delta !== 'number' || !Number.isFinite(props.delta)) return null
  const rounded = Number(props.delta.toFixed(1))
  if (Math.abs(rounded) < 0.1) return { text: '0.0', dir: 'flat' }
  return {
    text: `${rounded > 0 ? '+' : ''}${rounded.toFixed(1)} ${props.unit}`,
    dir: rounded > 0 ? 'up' : 'down',
  }
})

const timeText = computed(() => {
  if (!props.time) return 'WAIT REPORT'
  const date = new Date(props.time)
  const hh = String(date.getHours()).padStart(2, '0')
  const mm = String(date.getMinutes()).padStart(2, '0')
  const ss = String(date.getSeconds()).padStart(2, '0')
  return `${props.stale ? 'STALE' : 'SYNC'} ${hh}:${mm}:${ss}`
})

const hasSafeBand = computed(
  () => minRatio.value !== null && maxRatio.value !== null && maxRatio.value > minRatio.value,
)

/* 明日方舟标志性 16 格斜切分段能量矩阵 */
const SEGMENT_COUNT = 16
const segments = computed(() => {
  const activeCount = available.value ? Math.round(valueRatio.value * SEGMENT_COUNT) : 0
  return Array.from({ length: SEGMENT_COUNT }, (_, idx) => {
    const pos = (idx + 0.5) / SEGMENT_COUNT
    const inSafe =
      hasSafeBand.value && pos >= minRatio.value && pos <= maxRatio.value
    return {
      index: idx,
      active: idx < activeCount,
      head: activeCount > 0 && idx === activeCount - 1,
      inSafe,
    }
  })
})

/* 工程刻度尺条：取整后再夹紧，严格保证 left + width <= 100% */
const railSafeStyle = computed(() => {
  if (!hasSafeBand.value) {
    return { left: '0%', width: '0%' }
  }
  const start = Math.round(minRatio.value * 10000) / 100
  const end = Math.round(maxRatio.value * 10000) / 100
  const width = Math.max(0, Math.min(100 - start, Math.round((end - start) * 100) / 100))
  return {
    left: `${start.toFixed(2)}%`,
    width: `${width.toFixed(2)}%`,
  }
})

const railPinStyle = computed(() => ({
  left: `${(valueRatio.value * 100).toFixed(2)}%`,
}))
</script>

<template>
  <article
    class="metric-card panel-frame"
    :class="[
      accent,
      {
        'is-stale': stale,
        'is-empty': !available,
        'is-alert': alertState === 'high' || alertState === 'low',
      },
    ]"
  >
    <span class="bg-stencil" aria-hidden="true">{{ channelNo }}</span>

    <div class="metric-head">
      <div class="metric-title-wrap">
        <span class="frame-tab channel-tab">CH.{{ channelNo }}</span>
        <span class="metric-label">{{ title }}</span>
        <span class="metric-code">{{ code }}</span>
      </div>
      <span class="metric-status" :class="`tone-${statusMeta.tone}`">
        <i aria-hidden="true"></i>{{ statusMeta.label }}
        <span v-if="thresholdDistance">{{ thresholdDistance }} {{ unit }}</span>
      </span>
    </div>

    <div class="metric-body">
      <div class="metric-left">
        <div class="metric-number metric-value" :aria-label="`${title} ${display} ${unit}`">
          <span>{{ display }}</span>
          <span v-if="available" class="metric-unit">{{ unit }}</span>
        </div>

        <div class="metric-meta-line">
          <span class="metric-hint">{{ hint }}</span>
          <span v-if="deltaInfo" class="delta-badge" :class="`dir-${deltaInfo.dir}`">
            Δ {{ deltaInfo.text }}
          </span>
        </div>
      </div>

      <div class="metric-matrix" aria-hidden="true">
        <div class="matrix-head">
          <span class="matrix-kicker">LOAD // {{ scaleMin }}–{{ scaleMax }}</span>
          <strong class="matrix-pct">{{ available ? `${Math.round(valueRatio * 100)}%` : '—' }}</strong>
        </div>
        <div class="matrix-bars">
          <span
            v-for="seg in segments"
            :key="seg.index"
            class="matrix-cell"
            :class="{ active: seg.active, head: seg.head, safe: seg.inSafe }"
          ></span>
        </div>
      </div>
    </div>

    <div class="metric-rail-block">
      <div class="metric-rail" aria-hidden="true">
        <span v-if="hasSafeBand" class="rail-safe" :style="railSafeStyle"></span>
        <span v-if="available" class="rail-pin" :style="railPinStyle"></span>
      </div>
      <div class="metric-foot">
        <span class="metric-time" :class="{ warn: stale }">{{ timeText }}</span>
        <span class="metric-count" v-if="historyCount">{{ historyCount }} PTS</span>
      </div>
    </div>
  </article>
</template>

<style scoped>
.metric-card {
  --accent: var(--accent-temp);
  --accent-rgb: var(--accent-temp-rgb);
  position: relative;
  overflow: hidden;
  min-width: 0;
  padding: 15px clamp(14px, 1.45vw, 22px) 14px;
}

.metric-card::before {
  background: var(--accent);
}

.metric-card.humidity {
  --accent: var(--accent-humid);
  --accent-rgb: var(--accent-humid-rgb);
}

.metric-card.is-alert {
  --accent: var(--accent-danger);
  --accent-rgb: 199, 99, 99;
  border-color: rgba(199, 99, 99, 0.5);
  box-shadow: inset 0 2px 0 var(--accent-danger);
}

.metric-card.is-stale {
  box-shadow: inset 0 2px 0 var(--accent-warn);
}

.bg-stencil {
  position: absolute;
  right: 14px;
  top: 26px;
  font-family: var(--font-display);
  font-size: 96px;
  font-weight: 800;
  line-height: 0.85;
  color: rgba(255, 255, 255, 0.032);
  pointer-events: none;
  user-select: none;
}

.metric-head,
.metric-body,
.metric-rail-block {
  position: relative;
  z-index: 1;
}

.metric-head,
.metric-title-wrap,
.metric-meta-line,
.metric-foot {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
}

.metric-head {
  justify-content: space-between;
  gap: 6px 10px;
}

.metric-title-wrap {
  gap: 8px;
}

.channel-tab {
  background: var(--bg-inset);
  border: 1px solid var(--border-frame);
  border-left: 3px solid var(--accent);
  color: var(--ink-black);
}

.metric-label {
  font-size: 14px;
  font-weight: 700;
  color: var(--ink-black);
}

.metric-code {
  font-family: var(--font-mono);
  font-size: 10px;
  letter-spacing: 0.08em;
  color: var(--ink-muted);
}

.metric-status {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 22px;
  padding: 2px 8px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-inset);
  color: var(--ink-secondary);
  font-size: 11px;
  font-weight: 700;
  line-height: 1;
}

.metric-status i {
  width: 6px;
  height: 6px;
  background: currentColor;
  flex: none;
}

.metric-status.tone-ok {
  border-color: rgba(123, 168, 143, 0.34);
  background: var(--state-ok);
  color: var(--accent-ok);
}

.metric-status.tone-warn {
  border-color: rgba(196, 168, 104, 0.38);
  background: var(--state-warn);
  color: var(--accent-warn);
}

.metric-status.tone-alert {
  border-color: var(--accent-danger);
  background: var(--state-danger);
  color: var(--accent-danger);
}

.metric-status.tone-alert i {
  background: var(--accent-danger);
}

.metric-body {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
  margin-top: 10px;
}

.metric-left {
  min-width: 0;
  flex: 1 1 auto;
}

.metric-number {
  display: flex;
  align-items: baseline;
  gap: 8px;
  color: var(--ink-black);
  font-family: var(--font-display);
  font-size: clamp(44px, 4.8vw, 72px);
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  letter-spacing: -0.03em;
  line-height: 0.94;
}

.is-alert .metric-number {
  color: var(--accent-danger);
}

.is-empty .metric-number,
.is-stale .metric-number {
  color: var(--ink-muted);
}

.metric-unit {
  color: var(--accent);
  font-size: clamp(15px, 1.4vw, 22px);
  font-weight: 700;
  letter-spacing: 0;
}

.metric-meta-line {
  gap: 6px 12px;
  margin-top: 8px;
}

.metric-hint {
  font-size: 12px;
  color: var(--ink-secondary);
  overflow-wrap: anywhere;
}

.delta-badge,
.metric-foot {
  font-family: var(--font-mono);
  font-size: 11px;
  font-variant-numeric: tabular-nums;
}

.delta-badge {
  padding: 1px 6px;
  background: var(--bg-inset);
  border-left: 2px solid var(--border-default);
  color: var(--ink-secondary);
}

.delta-badge.dir-up {
  border-left-color: var(--accent-temp);
  color: var(--accent-temp);
}

.delta-badge.dir-down {
  border-left-color: var(--accent-humid);
  color: var(--accent-humid);
}

/* 方舟斜切分段能量矩阵 */
.metric-matrix {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 7px;
  flex: 0 0 auto;
  min-width: 138px;
}

.matrix-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  width: 100%;
  gap: 10px;
}

.matrix-kicker {
  font-family: var(--font-mono);
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 0.08em;
  color: var(--ink-muted);
}

.matrix-pct {
  font-family: var(--font-display);
  font-size: 18px;
  font-weight: 700;
  line-height: 1;
  color: var(--ink-black);
  font-variant-numeric: tabular-nums;
}

.matrix-bars {
  display: grid;
  grid-template-columns: repeat(16, 1fr);
  gap: 3px;
  width: 146px;
  height: 20px;
  padding: 3px 4px;
  background: var(--bg-inset);
  border: 1px solid var(--border-subtle);
}

.matrix-cell {
  position: relative;
  height: 100%;
  background: #1b1f24;
  transform: skewX(-14deg);
  transition: background 0.25s ease;
}

.matrix-cell.safe::after {
  content: '';
  position: absolute;
  left: 0;
  right: 0;
  bottom: -4px;
  height: 2px;
  background: rgba(var(--accent-rgb), 0.28);
}

/* 主体骨白克制单色，仅前端一格用低饱和主题色标出当前水位 */
.matrix-cell.active {
  background: rgba(236, 235, 230, 0.72);
}

.matrix-cell.active.head {
  background: var(--accent);
}

.metric-rail-block {
  margin-top: 12px;
}

.metric-rail {
  position: relative;
  height: 4px;
  background: var(--bg-inset);
  border: 1px solid var(--border-subtle);
}

.rail-safe {
  position: absolute;
  inset-block: 0;
  background: rgba(var(--accent-rgb), 0.26);
  border-inline: 1px solid rgba(var(--accent-rgb), 0.65);
  transition: left 0.3s ease, width 0.3s ease;
}

.rail-pin {
  position: absolute;
  top: 50%;
  width: 3px;
  height: 11px;
  background: var(--ink-black);
  transform: translate(-50%, -50%);
  transition: left 0.3s ease;
}

.metric-foot {
  justify-content: space-between;
  gap: 4px 12px;
  margin-top: 8px;
  color: var(--ink-muted);
}

.metric-time.warn {
  color: var(--accent-warn);
}

@media (max-width: 720px) {
  .metric-body {
    flex-direction: column;
    align-items: stretch;
  }

  .metric-matrix {
    align-items: flex-start;
    width: 100%;
  }

  .matrix-bars {
    width: 100%;
    height: 18px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .rail-safe,
  .rail-pin,
  .matrix-cell {
    transition: none;
  }
}
</style>
