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
})

const available = computed(() => typeof props.value === 'number' && Number.isFinite(props.value))
const display = computed(() => (available.value ? props.value.toFixed(1) : '—'))

const timeText = computed(() => {
  if (!props.time) return '等待设备上报'
  const date = new Date(props.time)
  const hh = String(date.getHours()).padStart(2, '0')
  const mm = String(date.getMinutes()).padStart(2, '0')
  const ss = String(date.getSeconds()).padStart(2, '0')
  return `${props.stale ? '数据陈旧' : '更新于'} ${hh}:${mm}:${ss}`
})
</script>

<template>
  <article class="metric-card" :class="[accent, { 'is-stale': stale, 'is-empty': !available }]">
    <span class="metric-corner" aria-hidden="true"></span>
    <div class="metric-head">
      <span class="metric-label"><i class="signal-dot" aria-hidden="true"></i>{{ title }}</span>
      <span class="metric-code">{{ code }}</span>
    </div>

    <div class="metric-body">
      <div class="metric-number" :aria-label="`${title} ${display} ${unit}`">
        {{ display }}<span v-if="available" class="metric-unit">{{ unit }}</span>
      </div>
      <div class="metric-icon" aria-hidden="true">
        <svg v-if="accent === 'temp'" viewBox="0 0 48 48" fill="none">
          <path d="M24 7a7 7 0 0 0-7 7v14.2a11 11 0 1 0 14 0V14a7 7 0 0 0-7-7Z" stroke="currentColor" stroke-width="2.4" />
          <path d="M24 17v16" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" />
          <circle cx="24" cy="35" r="4.2" fill="currentColor" />
        </svg>
        <svg v-else viewBox="0 0 48 48" fill="none">
          <path d="M27 8c0-2.3 2-4 4.2-3.4A16 16 0 1 1 12 27.6C12.8 20 19 14 27 13.5V8Z" stroke="currentColor" stroke-width="2.4" stroke-linejoin="round" />
          <path d="M27 22c4.5 3.4 7 7.2 7 10.2a7 7 0 0 1-14 0c0-3 2.5-6.8 7-10.2Z" fill="currentColor" opacity=".78" />
        </svg>
      </div>
    </div>

    <div class="metric-foot">
      <span class="metric-hint">{{ hint }}</span>
      <span class="metric-time" :class="{ warn: stale }">
        <i aria-hidden="true"></i>{{ timeText }}
      </span>
    </div>

    <div class="metric-track" aria-hidden="true">
      <span :style="{ width: available ? (accent === 'temp' ? '72%' : '61%') : '0%' }"></span>
    </div>
    <span class="metric-count" v-if="historyCount">{{ historyCount }} pts</span>
  </article>
</template>

<style scoped>
.metric-card {
  --accent: #ff9d62;
  --accent-rgb: 255, 157, 98;
  position: relative;
  overflow: hidden;
  min-height: 188px;
  padding: 20px 22px 16px;
  border: 1px solid rgba(var(--accent-rgb), 0.3);
  background:
    linear-gradient(135deg, rgba(var(--accent-rgb), 0.1), transparent 46%),
    linear-gradient(160deg, rgba(8, 29, 53, 0.93), rgba(3, 13, 27, 0.9));
  clip-path: polygon(0 0, calc(100% - 18px) 0, 100% 18px, 100% 100%, 18px 100%, 0 calc(100% - 18px));
  box-shadow: inset 0 0 34px rgba(var(--accent-rgb), 0.035);
}

.metric-card.humidity {
  --accent: #45d8ff;
  --accent-rgb: 69, 216, 255;
}

.metric-card::before {
  content: '';
  position: absolute;
  inset: 0;
  pointer-events: none;
  background: linear-gradient(90deg, rgba(var(--accent-rgb), 0.8), transparent 32%) top left / 100% 1px no-repeat;
  opacity: 0.7;
}

.metric-card.is-stale {
  border-color: rgba(255, 193, 92, 0.48);
}

.metric-card.is-empty {
  --accent: #6c89a6;
  --accent-rgb: 108, 137, 166;
}

.metric-corner {
  position: absolute;
  right: 13px;
  top: 13px;
  width: 26px;
  height: 26px;
  border-top: 1px solid rgba(var(--accent-rgb), 0.55);
  border-right: 1px solid rgba(var(--accent-rgb), 0.55);
  opacity: 0.5;
}

.metric-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.metric-label {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  letter-spacing: 0.16em;
  color: #a8c9e2;
}

.signal-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--accent);
  box-shadow: 0 0 10px var(--accent);
}

.metric-code {
  font-family: 'Bahnschrift', 'DIN Alternate', monospace;
  font-size: 10px;
  letter-spacing: 0.2em;
  color: rgba(140, 176, 203, 0.55);
}

.metric-body {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 16px;
}

.metric-number {
  font-family: 'Bahnschrift', 'DIN Alternate', 'Segoe UI', sans-serif;
  font-size: clamp(46px, 4.2vw, 62px);
  font-weight: 600;
  line-height: 0.95;
  letter-spacing: -0.03em;
  color: #f0fbff;
  text-shadow: 0 0 26px rgba(var(--accent-rgb), 0.28);
  font-variant-numeric: tabular-nums;
}

.is-empty .metric-number {
  color: #718ca5;
}

.metric-unit {
  margin-left: 7px;
  font-size: 17px;
  font-weight: 400;
  letter-spacing: 0;
  color: var(--accent);
  text-shadow: none;
}

.metric-icon {
  width: 46px;
  height: 46px;
  display: grid;
  place-items: center;
  color: var(--accent);
  border: 1px solid rgba(var(--accent-rgb), 0.22);
  background: rgba(var(--accent-rgb), 0.055);
  border-radius: 50%;
  box-shadow: 0 0 22px rgba(var(--accent-rgb), 0.12);
}

.metric-icon svg {
  width: 27px;
  height: 27px;
}

.metric-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  margin-top: 18px;
  font-size: 11px;
  color: #6f91ad;
}

.metric-hint {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.metric-time {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  white-space: nowrap;
  color: #86a8c4;
}

.metric-time i {
  width: 4px;
  height: 4px;
  border-radius: 50%;
  background: currentColor;
}

.metric-time.warn {
  color: #ffc15c;
}

.metric-track {
  position: absolute;
  left: 22px;
  right: 22px;
  bottom: 0;
  height: 2px;
  background: rgba(110, 150, 180, 0.14);
}

.metric-track span {
  display: block;
  height: 100%;
  background: linear-gradient(90deg, var(--accent), transparent);
  transition: width 0.8s ease;
}

.metric-count {
  position: absolute;
  right: 20px;
  bottom: 12px;
  font-family: monospace;
  font-size: 9px;
  letter-spacing: 0.1em;
  color: rgba(120, 160, 190, 0.4);
}

@media (max-width: 640px) {
  .metric-card {
    min-height: 162px;
    padding: 16px 18px 14px;
  }

  .metric-foot {
    margin-top: 14px;
    align-items: flex-start;
    flex-direction: column;
    gap: 5px;
  }

  .metric-count {
    display: none;
  }
}
</style>
