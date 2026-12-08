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

/* 终末地 240° 硬朗向量弧仪表 */
const CX = 48
const CY = 48
const RADIUS = 36
const START_DEG = 150
const SWEEP_DEG = 240
const ARC_LENGTH = 100

function polar(deg, r = RADIUS) {
  const rad = (deg * Math.PI) / 180
  return {
    x: CX + r * Math.cos(rad),
    y: CY + r * Math.sin(rad),
  }
}

function describeArc(startRatio, endRatio, r = RADIUS) {
  const s = clamp01(startRatio)
  const e = clamp01(endRatio)
  if (e <= s + 0.001) return ''
  const startAngle = START_DEG + s * SWEEP_DEG
  const endAngle = START_DEG + e * SWEEP_DEG
  const p1 = polar(startAngle, r)
  const p2 = polar(endAngle, r)
  const largeArc = endAngle - startAngle > 180 ? 1 : 0
  return `M ${p1.x.toFixed(2)} ${p1.y.toFixed(2)} A ${r} ${r} 0 ${largeArc} 1 ${p2.x.toFixed(2)} ${p2.y.toFixed(2)}`
}

const trackPath = describeArc(0, 1)
const safeBandPath = computed(() => {
  if (minRatio.value === null || maxRatio.value === null) return ''
  if (maxRatio.value <= minRatio.value) return ''
  return describeArc(minRatio.value, maxRatio.value, RADIUS)
})
const activeDashOffset = computed(() => ARC_LENGTH * (1 - (available.value ? valueRatio.value : 0)))
const tipPoint = computed(() => polar(START_DEG + valueRatio.value * SWEEP_DEG, RADIUS))

const ticks = Array.from({ length: 17 }, (_, i) => {
  const ratio = i / 16
  const deg = START_DEG + ratio * SWEEP_DEG
  const major = i % 4 === 0
  const outer = polar(deg, 45)
  const inner = polar(deg, major ? 40.5 : 42.6)
  return { x1: outer.x, y1: outer.y, x2: inner.x, y2: inner.y, major }
})

const hasSafeBand = computed(
  () => minRatio.value !== null && maxRatio.value !== null && maxRatio.value > minRatio.value,
)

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
    class="metric-card"
    :class="[
      accent,
      {
        'is-stale': stale,
        'is-empty': !available,
        'is-alert': alertState === 'high' || alertState === 'low',
      },
    ]"
  >
    <span class="bg-watermark" aria-hidden="true">{{ channelNo }}</span>

    <div class="metric-head">
      <div class="metric-title-wrap">
        <span class="channel-tag">CH.{{ channelNo }}</span>
        <span class="metric-label">{{ title }}</span>
        <span class="metric-code">{{ code }}</span>
      </div>
      <span class="metric-status" :class="`tone-${statusMeta.tone}`">
        <i aria-hidden="true"></i>{{ statusMeta.label }}
      </span>
    </div>

    <div class="metric-main">
      <div class="metric-readout">
        <div class="metric-number metric-value" :aria-label="`${title} ${display} ${unit}`">
          <span>{{ display }}</span>
          <span v-if="available" class="metric-unit">{{ unit }}</span>
        </div>

        <div class="metric-meta-line">
          <span v-if="deltaInfo" class="delta-badge" :class="`dir-${deltaInfo.dir}`">
            Δ {{ deltaInfo.text }}
          </span>
          <span class="metric-hint">{{ hint }}</span>
        </div>
      </div>

      <div class="metric-dial" aria-hidden="true">
        <svg viewBox="0 0 96 96" fill="none">
          <g class="dial-ticks">
            <line
              v-for="(tick, idx) in ticks"
              :key="idx"
              :x1="tick.x1"
              :y1="tick.y1"
              :x2="tick.x2"
              :y2="tick.y2"
              :class="{ major: tick.major }"
            />
          </g>

          <path :d="trackPath" class="dial-track" stroke-linecap="butt" />
          <path v-if="safeBandPath" :d="safeBandPath" class="dial-safe" stroke-linecap="butt" />
          <path
            :d="trackPath"
            pathLength="100"
            class="dial-progress"
            stroke-dasharray="100 100"
            :stroke-dashoffset="activeDashOffset"
            stroke-linecap="butt"
          />

          <rect
            v-if="available"
            :x="tipPoint.x - 2.6"
            :y="tipPoint.y - 2.6"
            width="5.2"
            height="5.2"
            class="dial-tip-core"
          />
        </svg>

        <div class="dial-center">
          <span class="dial-pct">{{ available ? `${Math.round(valueRatio * 100)}%` : '—' }}</span>
          <span class="dial-scale">{{ scaleMin }}–{{ scaleMax }}</span>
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
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  min-height: 204px;
  padding: 16px 20px 15px;
  background: var(--bg-surface);
  border: 1px solid var(--border-subtle);
  border-top: 3px solid var(--ink-black);
  box-shadow: var(--shadow-card);
  clip-path: polygon(0 0, 100% 0, 100% calc(100% - 14px), calc(100% - 14px) 100%, 0 100%);
  transition: border-color 0.2s ease, transform 0.2s ease;
}

.metric-card::after {
  content: '';
  position: absolute;
  right: 0;
  bottom: 0;
  width: 14px;
  height: 14px;
  background: linear-gradient(135deg, transparent 48%, var(--border-default) 50%, var(--bg-canvas) 54%);
  pointer-events: none;
}

.metric-card.humidity {
  --accent: var(--accent-humid);
  --accent-rgb: var(--accent-humid-rgb);
}

.metric-card.is-alert {
  --accent: var(--accent-danger);
  --accent-rgb: 214, 40, 57;
  border-top-color: var(--accent-danger);
  border-color: rgba(214, 40, 57, 0.45);
}

.metric-card.is-stale {
  border-top-color: var(--accent-warn);
}

.metric-card.is-empty {
  --accent: #848c9c;
  --accent-rgb: 132, 140, 156;
}

.bg-watermark {
  position: absolute;
  right: 12px;
  bottom: -14px;
  font-family: var(--font-display);
  font-size: 92px;
  font-weight: 700;
  line-height: 1;
  color: rgba(17, 19, 23, 0.038);
  pointer-events: none;
  user-select: none;
}

.metric-head,
.metric-main,
.metric-rail-block {
  position: relative;
  z-index: 1;
}

.metric-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.metric-title-wrap {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.channel-tag {
  display: inline-flex;
  align-items: center;
  height: 20px;
  padding: 0 6px;
  background: var(--ink-black);
  color: var(--ef-yellow);
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.06em;
}

.metric-label {
  font-size: 13px;
  font-weight: 600;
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
  height: 22px;
  padding: 0 8px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-surface-soft);
  font-size: 11px;
  font-weight: 600;
  color: var(--ink-secondary);
  white-space: nowrap;
}

.metric-status i {
  width: 6px;
  height: 6px;
  background: var(--ink-muted);
}

.metric-status.tone-ok {
  border-color: rgba(18, 138, 86, 0.3);
  color: var(--accent-ok);
  background: rgba(18, 138, 86, 0.07);
}

.metric-status.tone-ok i {
  background: var(--accent-ok);
}

.metric-status.tone-warn {
  border-color: rgba(181, 123, 0, 0.35);
  color: var(--accent-warn);
  background: rgba(244, 230, 0, 0.18);
}

.metric-status.tone-warn i {
  background: var(--accent-warn);
}

.metric-status.tone-alert {
  border-color: var(--accent-danger);
  background: var(--accent-danger);
  color: #ffffff;
}

.metric-status.tone-alert i {
  background: var(--ef-yellow);
}

.metric-main {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  margin-top: 12px;
}

.metric-readout {
  min-width: 0;
  flex: 1 1 auto;
}

.metric-number {
  display: flex;
  align-items: baseline;
  gap: 6px;
  font-family: var(--font-display);
  font-size: clamp(44px, 3.6vw, 56px);
  font-weight: 700;
  line-height: 0.94;
  letter-spacing: -0.03em;
  color: var(--ink-black);
  font-variant-numeric: tabular-nums;
}

.is-empty .metric-number {
  color: var(--ink-muted);
}

.metric-unit {
  font-size: 16px;
  font-weight: 600;
  letter-spacing: 0;
  color: var(--accent);
}

.metric-meta-line {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
  margin-top: 10px;
}

.delta-badge {
  display: inline-flex;
  align-items: center;
  padding: 1px 6px;
  background: var(--bg-inset);
  border-left: 2px solid var(--ink-muted);
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 600;
  color: var(--ink-dark);
  font-variant-numeric: tabular-nums;
}

.delta-badge.dir-up {
  border-left-color: var(--accent-temp);
  color: var(--accent-temp);
}

.delta-badge.dir-down {
  border-left-color: var(--accent-humid);
  color: var(--accent-humid);
}

.metric-hint {
  font-size: 11px;
  color: var(--ink-secondary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 100%;
}

/* 终末地精密向量仪盘 */
.metric-dial {
  position: relative;
  width: 94px;
  height: 94px;
  flex: 0 0 auto;
}

.metric-dial > svg {
  width: 100%;
  height: 100%;
  overflow: visible;
}

.dial-ticks line {
  stroke: #c4cad5;
  stroke-width: 1;
}

.dial-ticks line.major {
  stroke: var(--ink-black);
  stroke-width: 1.4;
}

.dial-track {
  stroke: #e2e5ec;
  stroke-width: 5.5;
}

.dial-safe {
  stroke: #c7cdd8;
  stroke-width: 5.5;
}

.dial-progress {
  stroke: var(--accent);
  stroke-width: 5.5;
  transition: stroke-dashoffset 0.55s cubic-bezier(0.22, 1, 0.36, 1);
}

.dial-tip-core {
  fill: var(--ink-black);
}

.dial-center {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 1px;
  padding-top: 4px;
}

.dial-pct {
  font-family: var(--font-mono);
  font-size: 13px;
  font-weight: 700;
  color: var(--ink-black);
  font-variant-numeric: tabular-nums;
}

.dial-scale {
  font-family: var(--font-mono);
  font-size: 9px;
  color: var(--ink-muted);
}

/* 底部斜纹刻度尺轨道 */
.metric-rail-block {
  margin-top: 14px;
}

.metric-rail {
  position: relative;
  height: 6px;
  background: #e4e7ee;
  border: 1px solid #d2d7e0;
}

.rail-safe {
  position: absolute;
  top: 0;
  bottom: 0;
  background: repeating-linear-gradient(
    -45deg,
    rgba(var(--accent-rgb), 0.28),
    rgba(var(--accent-rgb), 0.28) 4px,
    rgba(var(--accent-rgb), 0.1) 4px,
    rgba(var(--accent-rgb), 0.1) 8px
  );
  border-left: 1px solid var(--accent);
  border-right: 1px solid var(--accent);
  transition: left 0.3s ease, width 0.3s ease;
}

.rail-pin {
  position: absolute;
  top: 50%;
  width: 4px;
  height: 12px;
  background: var(--ink-black);
  transform: translate(-50%, -50%);
  transition: left 0.5s cubic-bezier(0.22, 1, 0.36, 1);
}

.metric-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: 8px;
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.04em;
  color: var(--ink-muted);
}

.metric-time.warn {
  color: var(--accent-warn);
}

@media (max-width: 640px) {
  .metric-card {
    min-height: 184px;
    padding: 14px 16px 13px;
  }

  .metric-dial {
    width: 84px;
    height: 84px;
  }

  .metric-number {
    font-size: 40px;
  }
}
</style>
