<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { api, ApiError } from './api'
import HistoryChart from './components/HistoryChart.vue'
import MetricCard from './components/MetricCard.vue'

const LEDS = [
  { id: 'led_1', label: '红灯', code: 'led_1', tone: 'red' },
  { id: 'led_2', label: '绿灯', code: 'led_2', tone: 'green' },
  { id: 'led_3', label: '蓝灯', code: 'led_3', tone: 'blue' },
]

const BUZZER_MODES = [
  { value: 0, label: '关闭', desc: '强制静音' },
  { value: 1, label: '强制开启', desc: '持续鸣响' },
  { value: 2, label: '自动报警', desc: '超限触发' },
]

const THRESHOLD_META = {
  temp_min: { label: '温度下限', min: 0, max: 50, unit: '°C' },
  temp_threshold: { label: '温度上限', min: 0, max: 50, unit: '°C' },
  humidity_min: { label: '湿度下限', min: 0, max: 100, unit: '%RH' },
  humidity_max: { label: '湿度上限', min: 0, max: 100, unit: '%RH' },
}
const THRESHOLD_FIELDS = Object.keys(THRESHOLD_META)

const health = ref(null)
const overview = ref(null)
const backendOnline = ref(false)
const backendChecked = ref(false)
const globalError = ref('')
const loading = ref(true)
const refreshing = ref(false)
const nowTick = ref(Date.now())
const lastOverviewAt = ref(0)
const toasts = ref([])
let toastSequence = 0
let pollTimer = null
let clockTimer = null
let waitTimer = null

/* ------------------------------------------------------------ 基础格式化 */
function pad(value) {
  return String(value).padStart(2, '0')
}

function formatTime(timestamp) {
  if (!timestamp) return '—'
  const date = new Date(timestamp)
  return `${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`
}

function formatFullTime(timestamp) {
  if (!timestamp) return '—'
  const date = new Date(timestamp)
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${formatTime(timestamp)}`
}

function toNumber(value) {
  if (value === null || value === undefined || value === '') return null
  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed : null
}

function formatThreshold(value) {
  const parsed = toNumber(value)
  return parsed === null ? '—' : parsed.toFixed(1)
}

function notify(message, tone = 'info') {
  const id = ++toastSequence
  toasts.value.push({ id, message, tone })
  window.setTimeout(() => {
    toasts.value = toasts.value.filter((toast) => toast.id !== id)
  }, 4600)
}

/* ---------------------------------------------------------------- 头部状态 */
const isMock = computed(() => Boolean(overview.value?.mock ?? health.value?.mock))
const isReal = computed(() => backendChecked.value && !isMock.value)
const deviceName = computed(
  () => overview.value?.device_name || health.value?.device_name || 'stm32f407_01',
)
const productId = computed(
  () => overview.value?.product_id || health.value?.product_id || '86XzdyZ2xJ',
)
const staleAfter = computed(
  () => toNumber(overview.value?.device?.stale_after_seconds) ?? 30,
)
const lastReportTime = computed(
  () => toNumber(overview.value?.device?.last_report_time) ?? null,
)
const dataAge = computed(() => {
  if (!lastReportTime.value) return null
  return Math.max(0, (nowTick.value - lastReportTime.value) / 1000)
})
const dataStatus = computed(() => {
  if (!backendChecked.value) return { key: 'wait', label: '连接中' }
  if (!backendOnline.value) return { key: 'offline', label: '链路中断' }
  if (!overview.value) return { key: 'nodata', label: '等待数据' }
  if (overview.value.device?.status === 'no_data') return { key: 'nodata', label: '暂无数据' }
  if (
    overview.value.device?.status === 'stale' ||
    (dataAge.value !== null && dataAge.value > staleAfter.value)
  ) {
    return { key: 'stale', label: '数据陈旧' }
  }
  return { key: 'live', label: '数据实时' }
})
const statusClass = computed(() => {
  const key = dataStatus.value.key
  if (key === 'live') return 'is-ok'
  if (key === 'stale') return 'is-warn'
  if (key === 'offline') return 'is-bad'
  return 'is-idle'
})
const lastReportAgo = computed(() => {
  if (dataAge.value === null) return '暂无上报'
  if (dataAge.value < 2) return '刚刚'
  if (dataAge.value < 60) return `${Math.round(dataAge.value)} 秒前`
  if (dataAge.value < 3600) return `${Math.floor(dataAge.value / 60)} 分钟前`
  return `${(dataAge.value / 3600).toFixed(1)} 小时前`
})
const dataStale = computed(() => ['stale', 'offline'].includes(dataStatus.value.key))

/* ---------------------------------------------------------------- 传感器 */
const temperatureSensor = computed(
  () => overview.value?.sensors?.CurrentTemperature ?? null,
)
const humiditySensor = computed(
  () => overview.value?.sensors?.CurrentHumidity ?? null,
)
const temperatureValue = computed(() => toNumber(temperatureSensor.value?.value))
const humidityValue = computed(() => toNumber(humiditySensor.value?.value))
const thresholds = computed(() => overview.value?.controls?.thresholds ?? {})

const tempRangeHint = computed(() => {
  const min = toNumber(thresholds.value.temp_min)
  const max = toNumber(thresholds.value.temp_threshold)
  if (min === null || max === null) return '报警区间等待设备回报'
  return `报警区间 ${min.toFixed(1)} – ${max.toFixed(1)} °C`
})
const humidityRangeHint = computed(() => {
  const min = toNumber(thresholds.value.humidity_min)
  const max = toNumber(thresholds.value.humidity_max)
  if (min === null || max === null) return '报警区间等待设备回报'
  return `报警区间 ${min.toFixed(1)} – ${max.toFixed(1)} %RH`
})

/* ---------------------------------------------------------------- 历史曲线 */
const historyMinutes = ref(30)
const historyOptions = [15, 30, 60]
const temperatureHistory = ref([])
const humidityHistory = ref([])
const historyLoading = ref(true)
const historyError = ref('')
const historyMeta = ref(null)
let historyRequest = 0

const tempThresholds = computed(() => {
  const list = []
  const min = toNumber(thresholds.value.temp_min)
  const max = toNumber(thresholds.value.temp_threshold)
  if (min !== null) list.push({ label: '下限', value: min, color: '#4aa8ff' })
  if (max !== null) list.push({ label: '上限', value: max, color: '#ff9d62' })
  return list
})
const humidityThresholds = computed(() => {
  const list = []
  const min = toNumber(thresholds.value.humidity_min)
  const max = toNumber(thresholds.value.humidity_max)
  if (min !== null) list.push({ label: '下限', value: min, color: '#4aa8ff' })
  if (max !== null) list.push({ label: '上限', value: max, color: '#45d8ff' })
  return list
})

function normalizeSeries(points) {
  if (!Array.isArray(points)) return []
  const map = new Map()
  for (const point of points) {
    const time = Number(point?.time)
    const value = Number(point?.value)
    if (Number.isFinite(time) && Number.isFinite(value)) map.set(time, { time, value })
  }
  return [...map.values()].sort((a, b) => a.time - b.time)
}

async function loadHistory() {
  const requestId = ++historyRequest
  historyLoading.value = true
  historyError.value = ''
  try {
    const data = await api.history(historyMinutes.value)
    if (requestId !== historyRequest) return
    temperatureHistory.value = normalizeSeries(data.series?.CurrentTemperature)
    humidityHistory.value = normalizeSeries(data.series?.CurrentHumidity)
    historyMeta.value = data
  } catch (error) {
    if (requestId !== historyRequest) return
    historyError.value = error.message
  } finally {
    if (requestId === historyRequest) historyLoading.value = false
  }
}

function changeHistoryRange(minutes) {
  if (minutes === historyMinutes.value) return
  historyMinutes.value = minutes
  loadHistory()
}

function appendLivePoint(targetRef, time, value) {
  const timestamp = Number(time)
  const numeric = Number(value)
  if (!Number.isFinite(timestamp) || !Number.isFinite(numeric)) return
  const points = targetRef.value
  if (!points.length) {
    targetRef.value = [{ time: timestamp, value: numeric }]
    return
  }
  const last = points[points.length - 1]
  if (timestamp === last.time) {
    points[points.length - 1] = { time: timestamp, value: numeric }
    targetRef.value = [...points]
    return
  }
  if (timestamp < last.time) {
    if (points.some((point) => point.time === timestamp)) return
    targetRef.value = [...points, { time: timestamp, value: numeric }].sort(
      (a, b) => a.time - b.time,
    )
    return
  }
  points.push({ time: timestamp, value: numeric })
  if (points.length > 1800) points.splice(0, points.length - 1800)
  targetRef.value = [...points]
}

function appendLiveReadings(data) {
  const temperature = data?.sensors?.CurrentTemperature
  const humidity = data?.sensors?.CurrentHumidity
  if (temperature?.available && temperature.time) {
    appendLivePoint(temperatureHistory, temperature.time, temperature.value)
  }
  if (humidity?.available && humidity.time) {
    appendLivePoint(humidityHistory, humidity.time, humidity.value)
  }
}

function applyReportedValues(values) {
  if (!values || !overview.value?.controls) return
  for (const [identifier, value] of Object.entries(values)) {
    if (identifier in overview.value.controls.leds) {
      overview.value.controls.leds[identifier] = value
    } else if (identifier === 'buzzer_mode' || identifier === 'buzzer_active') {
      overview.value.controls[identifier] = value
    } else if (identifier in overview.value.controls.thresholds) {
      overview.value.controls.thresholds[identifier] = value
    }
  }
}

/* ---------------------------------------------------------------- 数据轮询 */
async function refreshOverview({ silent = false } = {}) {
  if (refreshing.value) return
  refreshing.value = true
  try {
    const data = await api.overview()
    overview.value = data
    backendOnline.value = true
    backendChecked.value = true
    globalError.value = ''
    lastOverviewAt.value = Date.now()
    appendLiveReadings(data)
    syncThresholdForm(data.controls)
    checkPending()
  } catch (error) {
    backendOnline.value = false
    backendChecked.value = true
    globalError.value = error.message
    if (!silent) notify(error.message, 'error')
  } finally {
    refreshing.value = false
    loading.value = false
  }
}

async function loadHealth() {
  try {
    health.value = await api.health()
    backendOnline.value = true
  } catch (error) {
    backendOnline.value = false
    globalError.value = error.message
  } finally {
    backendChecked.value = true
  }
}

async function manualRefresh() {
  await Promise.all([loadHealth(), refreshOverview(), loadHistory()])
}

/* ---------------------------------------------------------------- LED 控制 */
const ledUi = reactive(
  Object.fromEntries(
    LEDS.map((led) => [led.id, { phase: 'idle', message: '', target: null, deadline: 0, timer: null }]),
  ),
)

function ledReported(id) {
  const value = overview.value?.controls?.leds?.[id]
  return typeof value === 'boolean' ? value : null
}

function ledBusy(id) {
  return ['sending', 'waiting'].includes(ledUi[id].phase)
}

function scheduleLedClear(id) {
  const ui = ledUi[id]
  if (ui.timer) window.clearTimeout(ui.timer)
  ui.timer = window.setTimeout(() => {
    if (ui.phase === 'success') {
      ui.phase = 'idle'
      ui.message = ''
    }
  }, 6500)
}

function ledSucceeded(id, message = '已执行 · 状态已确认') {
  const ui = ledUi[id]
  ui.phase = 'success'
  ui.message = message
  ui.deadline = 0
  scheduleLedClear(id)
}

function ledFailed(id, message) {
  const ui = ledUi[id]
  if (ui.timer) window.clearTimeout(ui.timer)
  ui.phase = 'error'
  ui.message = message
  ui.deadline = 0
}

async function toggleLed(id) {
  if (ledBusy(id)) return
  const current = ledReported(id)
  if (current === null) {
    notify('设备尚未回报该路灯状态，暂不能下发。', 'error')
    return
  }
  const target = !current
  const ui = ledUi[id]
  if (ui.timer) window.clearTimeout(ui.timer)
  ui.phase = 'sending'
  ui.message = '正在下发指令…'
  ui.target = target
  try {
    const result = await api.setLed(id, target)
    if (!result.ok) {
      ledFailed(id, result.message || '下发失败。')
      notify(result.message || '下发失败。', 'error')
      return
    }
    if (result.report?.confirmed) {
      applyReportedValues(result.report.values)
      ledSucceeded(id)
      notify(`${LEDS.find((led) => led.id === id).label}${target ? '已开启' : '已关闭'}，状态已确认。`, 'success')
      refreshOverview({ silent: true })
      return
    }
    ui.phase = 'waiting'
    ui.message = '设备已回执，等待属性回报…'
    ui.deadline = Date.now() + (Number(result.timeout_seconds) || 10) * 1000
    ensureWaitTimer()
  } catch (error) {
    ledFailed(id, error.message)
    notify(error.message, 'error')
  }
}

function checkLedPending(now) {
  let waiting = false
  for (const led of LEDS) {
    const ui = ledUi[led.id]
    if (ui.phase !== 'waiting') continue
    const reported = ledReported(led.id)
    if (reported === ui.target) {
      ledSucceeded(led.id)
      notify(`${led.label}状态已回报确认。`, 'success')
      continue
    }
    if (now >= ui.deadline) {
      ui.phase = 'error'
      ui.deadline = 0
      const last = reported === null ? '未知' : reported ? '开启' : '关闭'
      ui.message = `等待属性回报超时；设备最后确认状态：${last}`
      notify(`${led.label}等待属性回报超时。`, 'warning')
      continue
    }
    waiting = true
  }
  return waiting
}

/* --------------------------------------------------------------- 蜂鸣器 */
const buzzerUi = reactive({
  phase: 'idle',
  message: '',
  target: null,
  deadline: 0,
  timer: null,
})
const reportedBuzzerMode = computed(() => {
  const value = overview.value?.controls?.buzzer_mode
  return Number.isInteger(value) ? value : null
})
const buzzerActive = computed(() => {
  const value = overview.value?.controls?.buzzer_active
  return typeof value === 'boolean' ? value : null
})
const buzzerModeLabel = computed(() => {
  const mode = reportedBuzzerMode.value
  if (mode === null) return '模式未知'
  return BUZZER_MODES.find((item) => item.value === mode)?.label ?? '模式未知'
})
const buzzerBusy = computed(() => ['sending', 'waiting'].includes(buzzerUi.phase))

function clearBuzzerTimer() {
  if (buzzerUi.timer) {
    window.clearTimeout(buzzerUi.timer)
    buzzerUi.timer = null
  }
}

function buzzerSucceeded(message) {
  buzzerUi.phase = 'success'
  buzzerUi.message = message
  buzzerUi.deadline = 0
  clearBuzzerTimer()
  buzzerUi.timer = window.setTimeout(() => {
    if (buzzerUi.phase === 'success') {
      buzzerUi.phase = 'idle'
      buzzerUi.message = ''
    }
  }, 6500)
}

async function setBuzzer(mode) {
  if (buzzerBusy.value) return
  clearBuzzerTimer()
  buzzerUi.phase = 'sending'
  buzzerUi.message = '正在下发蜂鸣器模式…'
  buzzerUi.target = mode
  try {
    const result = await api.setBuzzer(mode)
    if (!result.ok) {
      buzzerUi.phase = 'error'
      buzzerUi.message = result.message || '下发失败。'
      notify(result.message || '下发失败。', 'error')
      return
    }
    if (result.report?.confirmed) {
      applyReportedValues(result.report.values)
      buzzerSucceeded('模式已确认 · 实际输出以设备回报为准')
      notify('蜂鸣器模式已确认。', 'success')
      refreshOverview({ silent: true })
      return
    }
    buzzerUi.phase = 'waiting'
    buzzerUi.message = '设备已回执，等待模式回报…'
    buzzerUi.deadline = Date.now() + (Number(result.timeout_seconds) || 10) * 1000
    ensureWaitTimer()
  } catch (error) {
    buzzerUi.phase = 'error'
    buzzerUi.message = error.message
    notify(error.message, 'error')
  }
}

function checkBuzzerPending(now) {
  if (buzzerUi.phase !== 'waiting') return false
  if (reportedBuzzerMode.value === buzzerUi.target) {
    buzzerSucceeded('模式已确认 · 实际输出以设备回报为准')
    notify('蜂鸣器模式已回报确认。', 'success')
    return false
  }
  if (now >= buzzerUi.deadline) {
    buzzerUi.phase = 'error'
    buzzerUi.deadline = 0
    buzzerUi.message = `等待模式回报超时；设备最后确认模式：${buzzerModeLabel.value}`
    notify('蜂鸣器等待模式回报超时。', 'warning')
    return false
  }
  return true
}

/* --------------------------------------------------------------- 阈值表单 */
const thresholdForm = reactive({
  temp_min: '',
  temp_threshold: '',
  humidity_min: '',
  humidity_max: '',
})
const thresholdErrors = reactive({})
const thresholdDirty = ref(false)
const thresholdSaving = ref(false)
const thresholdPending = ref(null)
const thresholdFeedback = reactive({ tone: '', text: '' })
const lastThresholds = ref(null)
const thresholdLocked = computed(
  () => thresholdSaving.value || thresholdPending.value?.phase === 'waiting',
)

function syncThresholdForm(controls, force = false) {
  const reported = controls?.thresholds
  if (!reported) return
  lastThresholds.value = { ...reported }
  if (!force && (thresholdDirty.value || thresholdLocked.value)) return
  for (const field of THRESHOLD_FIELDS) {
    const value = toNumber(reported[field])
    thresholdForm[field] = value === null ? '' : value.toFixed(1)
  }
}

function clearThresholdErrors() {
  for (const key of Object.keys(thresholdErrors)) delete thresholdErrors[key]
}

function setThresholdErrors(errors) {
  clearThresholdErrors()
  Object.assign(thresholdErrors, errors)
}

function markThresholdDirty(field) {
  thresholdDirty.value = true
  delete thresholdErrors[field]
  if (!thresholdLocked.value) {
    thresholdFeedback.tone = ''
    thresholdFeedback.text = ''
  }
}

function resetThresholdForm() {
  if (thresholdLocked.value) return
  thresholdDirty.value = false
  clearThresholdErrors()
  thresholdFeedback.tone = ''
  thresholdFeedback.text = ''
  syncThresholdForm(overview.value?.controls, true)
}

function validateThresholdForm() {
  const errors = {}
  const parsed = {}
  for (const field of THRESHOLD_FIELDS) {
    const meta = THRESHOLD_META[field]
    const raw = String(thresholdForm[field] ?? '').trim()
    if (raw === '') {
      errors[field] = `请输入${meta.label}`
      continue
    }
    const value = Number(raw)
    if (!Number.isFinite(value)) {
      errors[field] = `${meta.label}必须是数字`
      continue
    }
    if (Math.abs(value * 10 - Math.round(value * 10)) > 1e-7) {
      errors[field] = `${meta.label}最多保留 1 位小数`
      continue
    }
    if (value < meta.min || value > meta.max) {
      errors[field] = `${meta.label}必须在 ${meta.min}–${meta.max} ${meta.unit} 之间`
      continue
    }
    parsed[field] = Number(value.toFixed(1))
  }
  if (parsed.temp_min !== undefined && parsed.temp_threshold !== undefined) {
    if (parsed.temp_min > parsed.temp_threshold) {
      errors.temp_min = '温度下限不能高于温度上限'
    }
  }
  if (parsed.humidity_min !== undefined && parsed.humidity_max !== undefined) {
    if (parsed.humidity_min > parsed.humidity_max) {
      errors.humidity_min = '湿度下限不能高于湿度上限'
    }
  }
  setThresholdErrors(errors)
  return Object.keys(errors).length ? null : parsed
}

function applyReportedThresholds(values) {
  for (const field of THRESHOLD_FIELDS) {
    const value = toNumber(values?.[field])
    if (value !== null) thresholdForm[field] = value.toFixed(1)
  }
  thresholdDirty.value = false
}

async function saveThresholds() {
  if (thresholdSaving.value || thresholdPending.value?.phase === 'waiting') return
  const payload = validateThresholdForm()
  if (!payload) {
    thresholdFeedback.tone = 'error'
    thresholdFeedback.text = '请先修正标红的输入项。'
    return
  }
  thresholdSaving.value = true
  thresholdFeedback.tone = 'pending'
  thresholdFeedback.text = '四项阈值正在一次提交…'
  try {
    const result = await api.setThresholds(payload)
    if (!result.ok) {
      thresholdSaving.value = false
      thresholdFeedback.tone = 'error'
      thresholdFeedback.text = result.message || '阈值保存失败。'
      notify(result.message || '阈值保存失败。', 'error')
      return
    }
    if (result.report?.confirmed) {
      thresholdSaving.value = false
      applyReportedValues(result.report.values)
      applyReportedThresholds(result.report.values)
      thresholdFeedback.tone = 'success'
      thresholdFeedback.text = '保存成功，设备四项阈值均已回报确认。'
      notify('报警阈值已保存并确认。', 'success')
      refreshOverview({ silent: true })
      return
    }
    thresholdSaving.value = false
    thresholdFeedback.tone = 'pending'
    thresholdFeedback.text = '设备已回执，等待四项阈值属性回报…'
    thresholdPending.value = {
      phase: 'waiting',
      expected: { ...payload },
      deadline: Date.now() + (Number(result.timeout_seconds) || 10) * 1000,
    }
    ensureWaitTimer()
  } catch (error) {
    thresholdSaving.value = false
    thresholdFeedback.tone = 'error'
    thresholdFeedback.text = error.message
    if (error instanceof ApiError && error.payload?.error?.fields) {
      const mapped = {}
      for (const [key, message] of Object.entries(error.payload.error.fields)) {
        mapped[key.split('.').pop()] = String(message)
      }
      setThresholdErrors(mapped)
    }
    notify(error.message, 'error')
  }
}

function checkThresholdPending(now) {
  const pending = thresholdPending.value
  if (!pending || pending.phase !== 'waiting') return false
  const actual = overview.value?.controls?.thresholds
  const matched =
    actual &&
    THRESHOLD_FIELDS.every((field) => {
      const reported = toNumber(actual[field])
      const expected = toNumber(pending.expected[field])
      return reported !== null && expected !== null && Math.abs(reported - expected) <= 0.05
    })
  if (matched) {
    thresholdPending.value = null
    applyReportedThresholds(actual)
    thresholdFeedback.tone = 'success'
    thresholdFeedback.text = '保存成功，设备四项阈值均已回报确认。'
    notify('报警阈值已保存并确认。', 'success')
    return false
  }
  if (now >= pending.deadline) {
    thresholdPending.value = null
    thresholdFeedback.tone = 'error'
    thresholdFeedback.text = '等待阈值属性回报超时。设备最后确认值已保留，可重试保存。'
    notify('等待阈值属性回报超时。', 'warning')
    return false
  }
  return true
}

/* --------------------------------------------------------------- 等待计时器 */
function hasPending() {
  return (
    LEDS.some((led) => ledUi[led.id].phase === 'waiting') ||
    buzzerUi.phase === 'waiting' ||
    thresholdPending.value?.phase === 'waiting'
  )
}

function checkPending() {
  const now = Date.now()
  checkLedPending(now)
  checkBuzzerPending(now)
  checkThresholdPending(now)
}

function stopWaitTimer() {
  if (waitTimer) {
    window.clearInterval(waitTimer)
    waitTimer = null
  }
}

function ensureWaitTimer() {
  if (waitTimer) return
  waitTimer = window.setInterval(waitTick, 1200)
  waitTick()
}

async function waitTick() {
  const now = Date.now()
  checkPending()
  if (hasPending() && now - lastOverviewAt.value > 1400) {
    await refreshOverview({ silent: true })
    checkPending()
  }
  if (!hasPending()) stopWaitTimer()
}

/* --------------------------------------------------------------- 生命周期 */
function onVisibilityChange() {
  if (!document.hidden) {
    refreshOverview({ silent: true })
  }
}

onMounted(async () => {
  await loadHealth()
  await Promise.all([refreshOverview(), loadHistory()])
  pollTimer = window.setInterval(() => refreshOverview({ silent: true }), 5000)
  clockTimer = window.setInterval(() => {
    nowTick.value = Date.now()
  }, 1000)
  document.addEventListener('visibilitychange', onVisibilityChange)
})

onBeforeUnmount(() => {
  if (pollTimer) window.clearInterval(pollTimer)
  if (clockTimer) window.clearInterval(clockTimer)
  stopWaitTimer()
  for (const led of LEDS) {
    if (ledUi[led.id].timer) window.clearTimeout(ledUi[led.id].timer)
  }
  clearBuzzerTimer()
  document.removeEventListener('visibilitychange', onVisibilityChange)
})
</script>

<template>
  <div class="app-shell">
    <div class="ambient ambient-a" aria-hidden="true"></div>
    <div class="ambient ambient-b" aria-hidden="true"></div>
    <div class="grid-overlay" aria-hidden="true"></div>

    <header class="topbar">
      <div class="brand">
        <div class="brand-mark" aria-hidden="true">
          <svg viewBox="0 0 64 64" fill="none">
            <path d="M32 4 57 18v28L32 60 7 46V18Z" stroke="currentColor" stroke-width="1.4" opacity=".55" />
            <path d="M32 12 49 22v20L32 52 15 42V22Z" stroke="currentColor" stroke-width="1.2" opacity=".8" />
            <path d="M22 38V29M29 38V24M36 38V31M43 38V20" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" />
            <circle cx="43" cy="20" r="2.5" fill="currentColor" />
          </svg>
        </div>
        <div class="brand-copy">
          <p class="eyebrow">STM32F407 · ONENET THINGMODEL</p>
          <h1>云岚环境监控中枢</h1>
          <p class="brand-sub">ENVIRONMENT TELEMETRY &amp; CONTROL CONSOLE</p>
        </div>
      </div>

      <div class="top-status">
        <span class="status-chip" :class="backendOnline ? 'is-ok' : backendChecked ? 'is-bad' : 'is-idle'">
          <i aria-hidden="true"></i>{{ backendOnline ? '后端已连接' : backendChecked ? '后端未连接' : '正在连接' }}
        </span>
        <span class="status-chip" :class="statusClass" :title="`最后上报：${formatFullTime(lastReportTime)}`">
          <i aria-hidden="true"></i>{{ dataStatus.label }}
        </span>
        <span class="time-chip">
          <span>最后上报</span>
          <strong>{{ formatTime(lastReportTime) }}</strong>
          <small>{{ lastReportAgo }}</small>
        </span>
      </div>

      <div class="identity">
        <span class="identity-label">DEVICE</span>
        <strong>{{ deviceName }}</strong>
        <span class="identity-product">{{ productId }}</span>
      </div>
    </header>

    <div v-if="isMock" class="mock-banner" data-testid="mock-banner">
      <span class="mock-flag"><i aria-hidden="true"></i>模拟数据 · MOCK</span>
      <p>当前为本地模拟模式：温湿度、回执与设备状态均由模拟器生成，不会访问 OneNET，也不会控制真实开发板。</p>
      <span class="mock-code">SIM / 407</span>
    </div>

    <div v-if="globalError" class="error-banner" role="alert">
      <div class="error-icon" aria-hidden="true">!</div>
      <div class="error-copy">
        <strong>数据链路异常</strong>
        <p>{{ globalError }}</p>
      </div>
      <button type="button" class="btn-ghost small" :disabled="refreshing" @click="manualRefresh">
        {{ refreshing ? '重试中…' : '重新连接' }}
      </button>
    </div>

    <main class="layout">
      <section class="left-column" aria-label="实时读数与历史曲线">
        <div class="metrics-grid">
          <MetricCard
            title="当前温度"
            code="TEMP / 01"
            accent="temp"
            :value="temperatureValue"
            unit="°C"
            :time="temperatureSensor?.time"
            :stale="dataStale && temperatureValue !== null"
            :hint="tempRangeHint"
            :history-count="temperatureHistory.length"
          />
          <MetricCard
            title="当前湿度"
            code="HUMID / 02"
            accent="humidity"
            :value="humidityValue"
            unit="%RH"
            :time="humiditySensor?.time"
            :stale="dataStale && humidityValue !== null"
            :hint="humidityRangeHint"
            :history-count="humidityHistory.length"
          />
        </div>

        <div v-if="historyError" class="inline-error" role="alert">
          <span>历史曲线读取失败：{{ historyError }}</span>
          <button type="button" class="text-button" @click="loadHistory">重试</button>
        </div>

        <div class="range-row">
          <span class="range-label">HISTORY WINDOW</span>
          <div class="range-buttons" role="group" aria-label="历史时间范围">
            <button
              v-for="option in historyOptions"
              :key="option"
              type="button"
              class="range-button"
              :class="{ active: historyMinutes === option }"
              :aria-pressed="historyMinutes === option"
              @click="changeHistoryRange(option)"
            >
              {{ option }} 分钟
            </button>
          </div>
          <span class="range-hint">按设备上报时间 · 单页 ≤ 100 条</span>
        </div>

        <article class="panel chart-panel">
          <HistoryChart
            title="温度趋势"
            subtitle="TEMPERATURE TELEMETRY"
            unit="°C"
            color="#ff9d62"
            :data="temperatureHistory"
            :thresholds="tempThresholds"
            :loading="historyLoading"
            :range-label="`RECENT ${historyMinutes} MIN`"
          />
        </article>

        <article class="panel chart-panel">
          <HistoryChart
            title="湿度趋势"
            subtitle="HUMIDITY TELEMETRY"
            unit="%RH"
            color="#45d8ff"
            :data="humidityHistory"
            :thresholds="humidityThresholds"
            :loading="historyLoading"
            :range-label="`RECENT ${historyMinutes} MIN`"
          />
        </article>
      </section>

      <aside class="right-column" aria-label="设备状态与控制">
        <section class="panel link-panel">
          <header class="panel-head">
            <div>
              <span class="panel-index">LINK</span>
              <h2>数据链路</h2>
            </div>
            <span class="panel-note">{{ isMock ? 'SIMULATED' : 'CLOUD' }}</span>
          </header>
          <div class="link-row">
            <span class="link-tag up">UP</span>
            <p>DHT11 → STM32 → OneNET</p>
            <em>约 5 秒</em>
          </div>
          <div class="link-row">
            <span class="link-tag down">DOWN</span>
            <p>浏览器 → 后端 → OneNET → STM32</p>
            <em>属性设置</em>
          </div>
          <div class="link-meta">
            <span>最后上报 {{ formatFullTime(lastReportTime) }}</span>
            <span>{{ lastReportAgo }}</span>
          </div>
          <p class="link-note">OneNET 未提供简化的实时在线标记，本页以最后上报时间判断数据是否陈旧（阈值 {{ staleAfter }} 秒）。</p>
        </section>

        <section class="panel control-panel">
          <header class="panel-head">
            <div>
              <span class="panel-index">01</span>
              <h2>三路灯光</h2>
            </div>
            <span class="panel-note">独立下发</span>
          </header>

          <div class="led-list">
            <div v-for="led in LEDS" :key="led.id" class="led-item" :class="led.tone">
              <div class="led-identity">
                <span class="led-lamp" aria-hidden="true"></span>
                <div>
                  <strong>{{ led.label }}</strong>
                  <span>{{ led.code }}</span>
                </div>
              </div>
              <span class="led-state" :class="{ on: ledReported(led.id) === true }">
                <i aria-hidden="true"></i>
                {{ ledReported(led.id) === null ? '等待回报' : ledReported(led.id) ? '已开启' : '已关闭' }}
              </span>
              <button
                type="button"
                class="switch"
                role="switch"
                :aria-checked="ledReported(led.id) === true"
                :aria-label="`${led.label}开关`"
                :disabled="ledBusy(led.id) || ledReported(led.id) === null"
                :class="{ on: ledReported(led.id) === true }"
                @click="toggleLed(led.id)"
              >
                <span class="switch-track"><span class="switch-knob"></span></span>
              </button>
              <p v-if="ledUi[led.id].message" class="action-note" :class="`tone-${ledUi[led.id].phase}`">
                <span v-if="['sending', 'waiting'].includes(ledUi[led.id].phase)" class="mini-spinner" aria-hidden="true"></span>
                {{ ledUi[led.id].message }}
              </p>
            </div>
          </div>
          <p class="panel-footnote">开关只提交对应的一个字段；显示的是设备最近一次回报状态，不做乐观翻转。</p>
        </section>

        <section class="panel buzzer-panel">
          <header class="panel-head">
            <div>
              <span class="panel-index">02</span>
              <h2>蜂鸣器</h2>
            </div>
            <span class="panel-note">buzzer_mode</span>
          </header>

          <div class="mode-grid" role="radiogroup" aria-label="蜂鸣器模式">
            <button
              v-for="mode in BUZZER_MODES"
              :key="mode.value"
              type="button"
              role="radio"
              class="mode-button"
              :class="{ active: reportedBuzzerMode === mode.value }"
              :aria-checked="reportedBuzzerMode === mode.value"
              :disabled="buzzerBusy || reportedBuzzerMode === null"
              @click="setBuzzer(mode.value)"
            >
              <span class="mode-index">0{{ mode.value }}</span>
              <strong>{{ mode.label }}</strong>
              <small>{{ mode.desc }}</small>
            </button>
          </div>

          <div class="buzzer-live">
            <div>
              <span class="live-label">实际输出</span>
              <strong :class="{ ringing: buzzerActive === true }">
                {{ buzzerActive === null ? '等待回报' : buzzerActive ? '正在鸣响' : '静音' }}
              </strong>
            </div>
            <span class="buzzer-pill" :class="{ active: buzzerActive === true }">
              <i aria-hidden="true"></i>{{ buzzerModeLabel }}
            </span>
          </div>

          <p v-if="buzzerUi.message" class="action-note" :class="`tone-${buzzerUi.phase}`">
            <span v-if="['sending', 'waiting'].includes(buzzerUi.phase)" class="mini-spinner" aria-hidden="true"></span>
            {{ buzzerUi.message }}
          </p>
          <p class="panel-footnote">自动报警模式下，任一温湿度越过阈值即鸣响；实际状态以 buzzer_active 为准。</p>
        </section>

        <section class="panel threshold-panel">
          <header class="panel-head">
            <div>
              <span class="panel-index">03</span>
              <h2>报警阈值</h2>
            </div>
            <span class="panel-note">四项批量提交</span>
          </header>

          <form class="threshold-form" novalidate @submit.prevent="saveThresholds">
            <fieldset class="threshold-group" :disabled="thresholdLocked">
              <div class="threshold-group-head">
                <span>温度区间</span>
                <em>0 – 50 °C / 步长 0.1</em>
              </div>
              <div class="threshold-inputs">
                <label class="field">
                  <span>下限</span>
                  <span class="input-wrap" :class="{ invalid: thresholdErrors.temp_min }">
                    <input
                      v-model="thresholdForm.temp_min"
                      type="number"
                      inputmode="decimal"
                      min="0"
                      max="50"
                      step="0.1"
                      aria-label="温度报警下限"
                      :aria-invalid="Boolean(thresholdErrors.temp_min)"
                      @input="markThresholdDirty('temp_min')"
                    />
                    <em>°C</em>
                  </span>
                </label>
                <span class="range-dash" aria-hidden="true">—</span>
                <label class="field">
                  <span>上限</span>
                  <span class="input-wrap" :class="{ invalid: thresholdErrors.temp_threshold }">
                    <input
                      v-model="thresholdForm.temp_threshold"
                      type="number"
                      inputmode="decimal"
                      min="0"
                      max="50"
                      step="0.1"
                      aria-label="温度报警上限"
                      :aria-invalid="Boolean(thresholdErrors.temp_threshold)"
                      @input="markThresholdDirty('temp_threshold')"
                    />
                    <em>°C</em>
                  </span>
                </label>
              </div>
              <p v-if="thresholdErrors.temp_min" class="field-error">{{ thresholdErrors.temp_min }}</p>
              <p v-if="thresholdErrors.temp_threshold" class="field-error">{{ thresholdErrors.temp_threshold }}</p>
            </fieldset>

            <fieldset class="threshold-group" :disabled="thresholdLocked">
              <div class="threshold-group-head">
                <span>湿度区间</span>
                <em>0 – 100 %RH / 步长 0.1</em>
              </div>
              <div class="threshold-inputs">
                <label class="field">
                  <span>下限</span>
                  <span class="input-wrap" :class="{ invalid: thresholdErrors.humidity_min }">
                    <input
                      v-model="thresholdForm.humidity_min"
                      type="number"
                      inputmode="decimal"
                      min="0"
                      max="100"
                      step="0.1"
                      aria-label="湿度报警下限"
                      :aria-invalid="Boolean(thresholdErrors.humidity_min)"
                      @input="markThresholdDirty('humidity_min')"
                    />
                    <em>%RH</em>
                  </span>
                </label>
                <span class="range-dash" aria-hidden="true">—</span>
                <label class="field">
                  <span>上限</span>
                  <span class="input-wrap" :class="{ invalid: thresholdErrors.humidity_max }">
                    <input
                      v-model="thresholdForm.humidity_max"
                      type="number"
                      inputmode="decimal"
                      min="0"
                      max="100"
                      step="0.1"
                      aria-label="湿度报警上限"
                      :aria-invalid="Boolean(thresholdErrors.humidity_max)"
                      @input="markThresholdDirty('humidity_max')"
                    />
                    <em>%RH</em>
                  </span>
                </label>
              </div>
              <p v-if="thresholdErrors.humidity_min" class="field-error">{{ thresholdErrors.humidity_min }}</p>
              <p v-if="thresholdErrors.humidity_max" class="field-error">{{ thresholdErrors.humidity_max }}</p>
            </fieldset>

            <p v-if="thresholdFeedback.text" class="action-note threshold-feedback" :class="`tone-${thresholdFeedback.tone}`">
              <span v-if="['pending'].includes(thresholdFeedback.tone)" class="mini-spinner" aria-hidden="true"></span>
              {{ thresholdFeedback.text }}
            </p>

            <div class="threshold-actions">
              <button
                type="button"
                class="btn-ghost"
                :disabled="thresholdLocked"
                @click="resetThresholdForm"
              >
                恢复设备值
              </button>
              <button
                type="submit"
                class="btn-primary"
                :disabled="!thresholdDirty || thresholdLocked"
              >
                <span v-if="thresholdSaving" class="mini-spinner dark" aria-hidden="true"></span>
                {{ thresholdSaving ? '提交中…' : '保存阈值' }}
              </button>
            </div>
            <p class="panel-footnote">轮询刷新期间不会覆盖正在编辑的输入；保存时四项一次性提交。</p>
          </form>
        </section>
      </aside>
    </main>

    <footer class="app-footer">
      <span>数据源：{{ overview?.source_label || (isMock ? '模拟数据' : 'OneNET 物模型') }} · 轮询 5 秒 · 历史分页 ≤ 100 条/页</span>
      <span class="footer-code">{{ isMock ? 'SIMULATION' : 'ONENET CLOUD' }} · DASHBOARD v1.0</span>
    </footer>

    <div class="toast-stack" aria-live="polite">
      <transition-group name="toast">
        <div v-for="toast in toasts" :key="toast.id" class="toast" :class="`toast-${toast.tone}`">
          <span class="toast-dot" aria-hidden="true"></span>
          <span>{{ toast.message }}</span>
        </div>
      </transition-group>
    </div>
  </div>
</template>

<style scoped>
/* 布局 */
.app-shell {
  position: relative;
  z-index: 1;
  width: min(1620px, 100%);
  margin: 0 auto;
  padding: 22px 28px 24px;
}

.topbar {
  position: relative;
  display: grid;
  grid-template-columns: minmax(330px, 1.1fr) auto auto;
  align-items: center;
  gap: 26px;
  padding: 12px 20px 16px;
  border-bottom: 1px solid rgba(63, 168, 226, 0.22);
}

.topbar::after {
  content: '';
  position: absolute;
  left: 0;
  bottom: -1px;
  width: 34%;
  height: 1px;
  background: linear-gradient(90deg, #45d8ff, transparent);
  box-shadow: 0 0 8px rgba(69, 216, 255, 0.55);
}

.brand {
  display: flex;
  align-items: center;
  gap: 16px;
  min-width: 0;
}

.brand-mark {
  width: 56px;
  height: 56px;
  color: #45d8ff;
  filter: drop-shadow(0 0 10px rgba(69, 216, 255, 0.3));
  flex: 0 0 auto;
}

.brand-mark svg {
  width: 100%;
  height: 100%;
}

.brand-copy {
  min-width: 0;
}

.eyebrow {
  margin: 0 0 4px;
  font-family: 'Bahnschrift', 'DIN Alternate', monospace;
  font-size: 9px;
  letter-spacing: 0.24em;
  color: #5c87a8;
}

.brand h1 {
  margin: 0;
  font-size: clamp(21px, 2vw, 30px);
  font-weight: 500;
  letter-spacing: 0.18em;
  line-height: 1.15;
  color: #e9f9ff;
  text-shadow: 0 0 30px rgba(69, 216, 255, 0.22);
  white-space: nowrap;
}

.brand-sub {
  margin: 4px 0 0;
  font-family: 'Bahnschrift', monospace;
  font-size: 8px;
  letter-spacing: 0.18em;
  color: #3f6987;
}

.top-status {
  display: flex;
  align-items: center;
  gap: 9px;
  flex-wrap: wrap;
  justify-content: flex-end;
}

.status-chip {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  height: 27px;
  padding: 0 10px;
  border: 1px solid rgba(93, 137, 170, 0.24);
  background: rgba(7, 24, 44, 0.56);
  font-size: 10px;
  letter-spacing: 0.06em;
  color: #88a9c4;
  white-space: nowrap;
}

.status-chip i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #6687a1;
}

.status-chip.is-ok {
  border-color: rgba(69, 240, 178, 0.28);
  color: #9fe7cc;
}

.status-chip.is-ok i {
  background: #45f0b2;
  box-shadow: 0 0 8px #45f0b2;
}

.status-chip.is-warn {
  border-color: rgba(255, 193, 92, 0.34);
  color: #ffd28a;
}

.status-chip.is-warn i {
  background: #ffc15c;
  box-shadow: 0 0 8px #ffc15c;
}

.status-chip.is-bad {
  border-color: rgba(255, 93, 115, 0.38);
  color: #ff9dab;
}

.status-chip.is-bad i {
  background: #ff5d73;
  box-shadow: 0 0 8px #ff5d73;
  animation: blink 1.5s ease-in-out infinite;
}

.status-chip.is-idle {
  color: #7f9db6;
}

.time-chip {
  display: flex;
  align-items: baseline;
  gap: 7px;
  height: 27px;
  padding: 0 10px;
  border-left: 1px solid rgba(93, 137, 170, 0.22);
  white-space: nowrap;
}

.time-chip > span {
  font-size: 9px;
  letter-spacing: 0.08em;
  color: #587b98;
}

.time-chip strong {
  font-family: 'Bahnschrift', monospace;
  font-size: 14px;
  font-weight: 500;
  color: #cfeafa;
  font-variant-numeric: tabular-nums;
}

.time-chip small {
  font-size: 9px;
  color: #5d809e;
}

.identity {
  min-width: 150px;
  padding-left: 18px;
  border-left: 1px solid rgba(93, 137, 170, 0.22);
  text-align: right;
}

.identity-label {
  display: block;
  font-family: 'Bahnschrift', monospace;
  font-size: 8px;
  letter-spacing: 0.22em;
  color: #4e718e;
}

.identity strong {
  display: block;
  margin-top: 3px;
  font-family: 'Bahnschrift', monospace;
  font-size: 14px;
  font-weight: 500;
  letter-spacing: 0.06em;
  color: #d8f1ff;
}

.identity-product {
  display: block;
  margin-top: 2px;
  font-family: monospace;
  font-size: 9px;
  color: #4f7591;
}

/* 模拟模式提示 */
.mock-banner {
  position: relative;
  display: flex;
  align-items: center;
  gap: 14px;
  margin: 14px 0 0;
  padding: 9px 14px;
  border: 1px dashed rgba(255, 193, 92, 0.4);
  background:
    repeating-linear-gradient(135deg, rgba(255, 193, 92, 0.045) 0 12px, transparent 12px 24px),
    rgba(24, 22, 14, 0.36);
  color: #ffd28a;
  font-size: 11px;
}

.mock-flag {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex: 0 0 auto;
  padding: 4px 9px;
  border: 1px solid rgba(255, 193, 92, 0.5);
  background: rgba(255, 193, 92, 0.12);
  font-family: 'Bahnschrift', monospace;
  font-size: 10px;
  letter-spacing: 0.14em;
  color: #ffd88f;
}

.mock-flag i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #ffc15c;
  box-shadow: 0 0 8px #ffc15c;
  animation: blink 1.8s ease-in-out infinite;
}

.mock-banner p {
  margin: 0;
  flex: 1;
  line-height: 1.5;
  color: #c6a96f;
}

.mock-code {
  font-family: monospace;
  font-size: 9px;
  letter-spacing: 0.18em;
  color: #8c774b;
  flex: 0 0 auto;
}

/* 错误横幅 */
.error-banner {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 14px;
  padding: 11px 14px;
  border: 1px solid rgba(255, 93, 115, 0.36);
  background: rgba(64, 13, 25, 0.34);
}

.error-icon {
  width: 26px;
  height: 26px;
  flex: 0 0 auto;
  display: grid;
  place-items: center;
  border: 1px solid rgba(255, 93, 115, 0.6);
  color: #ff8a9b;
  font-family: monospace;
  font-size: 14px;
}

.error-copy {
  flex: 1;
  min-width: 0;
}

.error-copy strong {
  display: block;
  font-size: 11px;
  letter-spacing: 0.08em;
  color: #ff9dab;
}

.error-copy p {
  margin: 3px 0 0;
  font-size: 11px;
  line-height: 1.5;
  color: #d99ba5;
  overflow-wrap: anywhere;
}

/* 主布局 */
.layout {
  display: grid;
  grid-template-columns: minmax(0, 1.72fr) minmax(350px, 0.92fr);
  gap: 16px;
  margin-top: 16px;
  align-items: start;
}

.left-column,
.right-column {
  display: flex;
  flex-direction: column;
  gap: 14px;
  min-width: 0;
}

.metrics-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
}

.panel {
  position: relative;
  padding: 15px 16px 14px;
  border: 1px solid rgba(54, 137, 191, 0.28);
  background:
    linear-gradient(145deg, rgba(9, 31, 57, 0.82), rgba(3, 14, 28, 0.86));
  box-shadow: inset 0 0 60px rgba(28, 102, 155, 0.035);
  clip-path: polygon(0 0, calc(100% - 14px) 0, 100% 14px, 100% 100%, 14px 100%, 0 calc(100% - 14px));
}

.panel::before {
  content: '';
  position: absolute;
  top: 0;
  left: 16px;
  width: 44px;
  height: 1px;
  background: #45d8ff;
  opacity: 0.65;
  box-shadow: 0 0 7px rgba(69, 216, 255, 0.6);
}

.chart-panel {
  padding: 14px 16px 4px;
}

.panel-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 11px;
}

.panel-head > div {
  display: flex;
  align-items: baseline;
  gap: 9px;
}

.panel-index {
  font-family: 'Bahnschrift', monospace;
  font-size: 8px;
  letter-spacing: 0.18em;
  color: #3f7597;
}

.panel-head h2 {
  margin: 0;
  font-size: 14px;
  font-weight: 500;
  letter-spacing: 0.12em;
  color: #d8eefb;
}

.panel-note {
  font-family: 'Bahnschrift', monospace;
  font-size: 8px;
  letter-spacing: 0.16em;
  color: #4f728e;
  padding-top: 3px;
  text-transform: uppercase;
}

.panel-footnote {
  margin: 10px 0 0;
  font-size: 9px;
  line-height: 1.6;
  color: #577793;
}

/* 时间范围 */
.range-row {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 0 2px;
}

.range-label {
  font-family: 'Bahnschrift', monospace;
  font-size: 8px;
  letter-spacing: 0.18em;
  color: #4b708e;
}

.range-buttons {
  display: flex;
  gap: 4px;
}

.range-button {
  border: 1px solid rgba(72, 128, 167, 0.25);
  background: rgba(7, 25, 45, 0.5);
  color: #7495b0;
  font-family: inherit;
  font-size: 10px;
  letter-spacing: 0.05em;
  padding: 4px 9px;
  cursor: pointer;
  transition: border-color 0.18s, color 0.18s, background 0.18s;
}

.range-button:hover {
  border-color: rgba(69, 216, 255, 0.45);
  color: #bde9fa;
}

.range-button.active {
  border-color: rgba(69, 216, 255, 0.55);
  background: rgba(69, 216, 255, 0.1);
  color: #7fe7ff;
  box-shadow: inset 0 0 14px rgba(69, 216, 255, 0.06);
}

.range-hint {
  margin-left: auto;
  font-size: 9px;
  color: #4b6d89;
}

.inline-error {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 8px 12px;
  border: 1px solid rgba(255, 193, 92, 0.3);
  background: rgba(62, 43, 10, 0.28);
  font-size: 10px;
  color: #e4bc74;
}

.text-button {
  border: 0;
  background: none;
  color: #7fe7ff;
  font-family: inherit;
  font-size: 10px;
  cursor: pointer;
  text-decoration: underline;
  text-underline-offset: 3px;
}

/* 链路面板 */
.link-row {
  display: grid;
  grid-template-columns: 38px minmax(0, 1fr) auto;
  align-items: center;
  gap: 8px;
  padding: 7px 0;
  border-bottom: 1px dashed rgba(64, 122, 162, 0.17);
}

.link-tag {
  font-family: 'Bahnschrift', monospace;
  font-size: 8px;
  letter-spacing: 0.12em;
  text-align: center;
  padding: 3px 0;
  border: 1px solid rgba(69, 216, 255, 0.28);
  color: #64c9e9;
}

.link-tag.down {
  border-color: rgba(255, 157, 98, 0.3);
  color: #e6a276;
}

.link-row p {
  margin: 0;
  font-size: 10px;
  color: #a7c6dd;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.link-row em {
  font-style: normal;
  font-size: 9px;
  color: #517491;
  white-space: nowrap;
}

.link-meta {
  display: flex;
  justify-content: space-between;
  gap: 10px;
  margin-top: 9px;
  font-family: 'Bahnschrift', monospace;
  font-size: 9px;
  color: #5a7d99;
}

.link-note {
  margin: 8px 0 0;
  font-size: 9px;
  line-height: 1.55;
  color: #4e6d87;
}

/* LED */
.led-list {
  display: flex;
  flex-direction: column;
}

.led-item {
  --led: #ff5d73;
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto auto;
  grid-template-areas:
    'identity state switch'
    'note note note';
  align-items: center;
  gap: 10px;
  padding: 10px 0;
  border-bottom: 1px solid rgba(60, 119, 159, 0.15);
}

.led-item:last-child {
  border-bottom: 0;
}

.led-item.green {
  --led: #45f0b2;
}

.led-item.blue {
  --led: #4aa8ff;
}

.led-identity {
  grid-area: identity;
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.led-lamp {
  position: relative;
  width: 22px;
  height: 22px;
  border-radius: 50%;
  border: 1px solid color-mix(in srgb, var(--led) 55%, transparent);
  background: radial-gradient(circle at 38% 32%, rgba(255, 255, 255, 0.24), transparent 46%), color-mix(in srgb, var(--led) 18%, #061a2d);
  box-shadow: inset 0 0 8px color-mix(in srgb, var(--led) 20%, transparent);
  flex: 0 0 auto;
}

.led-lamp::after {
  content: '';
  position: absolute;
  inset: 6px;
  border-radius: 50%;
  background: var(--led);
  opacity: 0.18;
  transition: opacity 0.2s, box-shadow 0.2s;
}

.led-item:has(.led-state.on) .led-lamp::after {
  opacity: 1;
  box-shadow: 0 0 12px var(--led), 0 0 24px color-mix(in srgb, var(--led) 55%, transparent);
}

.led-identity strong {
  display: block;
  font-size: 12px;
  font-weight: 500;
  letter-spacing: 0.08em;
  color: #d4ebf8;
}

.led-identity div > span {
  display: block;
  margin-top: 2px;
  font-family: monospace;
  font-size: 8px;
  color: #4f728e;
}

.led-state {
  grid-area: state;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 9px;
  color: #7797b0;
  white-space: nowrap;
}

.led-state i {
  width: 4px;
  height: 4px;
  border-radius: 50%;
  background: currentColor;
}

.led-state.on {
  color: var(--led);
}

.switch {
  grid-area: switch;
  border: 0;
  padding: 3px;
  background: transparent;
  cursor: pointer;
}

.switch:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}

.switch-track {
  position: relative;
  display: block;
  width: 46px;
  height: 23px;
  border: 1px solid rgba(99, 139, 168, 0.38);
  background: rgba(10, 30, 49, 0.9);
  transition: border-color 0.2s, background 0.2s, box-shadow 0.2s;
  clip-path: polygon(0 0, calc(100% - 6px) 0, 100% 6px, 100% 100%, 6px 100%, 0 calc(100% - 6px));
}

.switch-knob {
  position: absolute;
  top: 3px;
  left: 3px;
  width: 15px;
  height: 15px;
  background: #557590;
  transition: transform 0.2s ease, background 0.2s, box-shadow 0.2s;
}

.switch.on .switch-track {
  border-color: color-mix(in srgb, var(--led) 65%, transparent);
  background: color-mix(in srgb, var(--led) 15%, rgba(10, 30, 49, 0.9));
  box-shadow: 0 0 12px color-mix(in srgb, var(--led) 22%, transparent);
}

.switch.on .switch-knob {
  transform: translateX(23px);
  background: var(--led);
  box-shadow: 0 0 8px var(--led);
}

.switch:focus-visible .switch-track {
  outline: 2px solid #7fe7ff;
  outline-offset: 2px;
}

.action-note {
  grid-area: note;
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 0;
  font-size: 9px;
  line-height: 1.5;
  color: #6e91ac;
}

.action-note.tone-success {
  color: #6fd8b2;
}

.action-note.tone-error {
  color: #ff8899;
}

.action-note.tone-waiting,
.action-note.tone-pending {
  color: #ffce7a;
}

/* 蜂鸣器 */
.mode-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 6px;
}

.mode-button {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 3px;
  padding: 9px 9px 8px;
  border: 1px solid rgba(73, 126, 163, 0.25);
  background: rgba(6, 22, 40, 0.55);
  color: #88a6bd;
  text-align: left;
  font-family: inherit;
  cursor: pointer;
  transition: border-color 0.18s, background 0.18s, color 0.18s;
  clip-path: polygon(0 0, calc(100% - 7px) 0, 100% 7px, 100% 100%, 0 100%);
}

.mode-button:hover:not(:disabled) {
  border-color: rgba(69, 216, 255, 0.42);
  color: #c6e8f7;
}

.mode-button.active {
  border-color: rgba(69, 216, 255, 0.62);
  background: linear-gradient(150deg, rgba(69, 216, 255, 0.14), rgba(7, 25, 44, 0.7));
  color: #7fe7ff;
}

.mode-button:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}

.mode-index {
  font-family: monospace;
  font-size: 8px;
  letter-spacing: 0.1em;
  color: #4f748f;
}

.mode-button strong {
  font-size: 11px;
  font-weight: 500;
  letter-spacing: 0.04em;
  white-space: nowrap;
}

.mode-button small {
  font-size: 8px;
  color: #587a94;
  white-space: nowrap;
}

.mode-button.active small {
  color: #6ba6bf;
}

.buzzer-live {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-top: 10px;
  padding-top: 9px;
  border-top: 1px dashed rgba(64, 122, 162, 0.18);
}

.buzzer-live > div {
  display: flex;
  align-items: baseline;
  gap: 8px;
}

.live-label {
  font-size: 9px;
  color: #5c7e99;
}

.buzzer-live strong {
  font-size: 12px;
  font-weight: 500;
  letter-spacing: 0.06em;
  color: #9ab8cc;
}

.buzzer-live strong.ringing {
  color: #ff9d62;
  text-shadow: 0 0 12px rgba(255, 157, 98, 0.4);
}

.buzzer-pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 3px 7px;
  border: 1px solid rgba(87, 132, 163, 0.3);
  font-size: 8px;
  color: #6f90a9;
}

.buzzer-pill i {
  width: 4px;
  height: 4px;
  border-radius: 50%;
  background: currentColor;
}

.buzzer-pill.active {
  border-color: rgba(255, 157, 98, 0.4);
  color: #ffb37f;
}

/* 阈值 */
.threshold-form {
  display: flex;
  flex-direction: column;
  gap: 9px;
}

.threshold-group {
  margin: 0;
  padding: 9px 10px 8px;
  border: 1px solid rgba(61, 115, 153, 0.2);
  background: rgba(5, 20, 37, 0.38);
  min-width: 0;
}

.threshold-group:disabled {
  opacity: 0.72;
}

.threshold-group-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 7px;
}

.threshold-group-head span {
  font-size: 10px;
  letter-spacing: 0.08em;
  color: #9bbcd3;
}

.threshold-group-head em {
  font-style: normal;
  font-size: 8px;
  color: #4f718c;
}

.threshold-inputs {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 12px minmax(0, 1fr);
  align-items: end;
  gap: 6px;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.field > span:first-child {
  font-size: 8px;
  color: #5d7f9a;
}

.input-wrap {
  display: flex;
  align-items: center;
  border: 1px solid rgba(67, 120, 157, 0.32);
  background: rgba(3, 14, 27, 0.72);
  transition: border-color 0.18s, box-shadow 0.18s;
}

.input-wrap:focus-within {
  border-color: rgba(69, 216, 255, 0.62);
  box-shadow: 0 0 0 1px rgba(69, 216, 255, 0.1);
}

.input-wrap.invalid {
  border-color: rgba(255, 93, 115, 0.65);
}

.input-wrap input {
  width: 100%;
  min-width: 0;
  padding: 6px 4px 6px 8px;
  border: 0;
  background: transparent;
  color: #e7f8ff;
  font-family: 'Bahnschrift', monospace;
  font-size: 15px;
  font-variant-numeric: tabular-nums;
  outline: none;
}

.input-wrap input::-webkit-outer-spin-button,
.input-wrap input::-webkit-inner-spin-button {
  -webkit-appearance: none;
  margin: 0;
}

.input-wrap input[type='number'] {
  -moz-appearance: textfield;
  appearance: textfield;
}

.input-wrap em {
  flex: 0 0 auto;
  padding-right: 7px;
  font-style: normal;
  font-size: 8px;
  color: #5e819d;
}

.range-dash {
  padding-bottom: 11px;
  text-align: center;
  color: #3f6682;
  font-size: 10px;
}

.field-error {
  margin: 6px 0 0;
  font-size: 9px;
  color: #ff8fa0;
}

.threshold-feedback {
  padding: 2px 0;
}

.threshold-actions {
  display: flex;
  justify-content: flex-end;
  gap: 7px;
  padding-top: 2px;
}

/* 按钮 */
.btn-primary,
.btn-ghost {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  border: 1px solid transparent;
  font-family: inherit;
  font-size: 10px;
  letter-spacing: 0.08em;
  padding: 8px 14px;
  cursor: pointer;
  transition: background 0.18s, border-color 0.18s, color 0.18s, box-shadow 0.18s;
  clip-path: polygon(0 0, calc(100% - 7px) 0, 100% 7px, 100% 100%, 7px 100%, 0 calc(100% - 7px));
}

.btn-primary {
  border-color: rgba(69, 216, 255, 0.55);
  background: linear-gradient(135deg, rgba(35, 151, 206, 0.3), rgba(26, 85, 137, 0.36));
  color: #c8f5ff;
  box-shadow: inset 0 0 18px rgba(69, 216, 255, 0.08);
}

.btn-primary:hover:not(:disabled) {
  background: linear-gradient(135deg, rgba(45, 181, 239, 0.4), rgba(29, 104, 165, 0.44));
  box-shadow: 0 0 18px rgba(69, 216, 255, 0.13);
}

.btn-primary:disabled,
.btn-ghost:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.btn-ghost {
  border-color: rgba(87, 132, 163, 0.32);
  background: rgba(6, 22, 40, 0.5);
  color: #8aa9c0;
}

.btn-ghost:hover:not(:disabled) {
  border-color: rgba(69, 216, 255, 0.42);
  color: #c2e9f8;
}

.btn-ghost.small {
  padding: 6px 10px;
  font-size: 9px;
  flex: 0 0 auto;
}

.mini-spinner {
  width: 9px;
  height: 9px;
  border: 1px solid rgba(255, 193, 92, 0.3);
  border-top-color: #ffc15c;
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
  flex: 0 0 auto;
}

.mini-spinner.dark {
  border-color: rgba(4, 24, 42, 0.35);
  border-top-color: #062238;
}

/* 底部 */
.app-footer {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  margin-top: 18px;
  padding-top: 11px;
  border-top: 1px solid rgba(63, 168, 226, 0.12);
  font-family: 'Bahnschrift', monospace;
  font-size: 8px;
  letter-spacing: 0.08em;
  color: #41617c;
}

.footer-code {
  color: #355971;
}

/* Toast */
.toast-stack {
  position: fixed;
  top: 20px;
  right: 22px;
  z-index: 100;
  display: flex;
  flex-direction: column;
  gap: 7px;
  pointer-events: none;
  max-width: min(360px, calc(100vw - 32px));
}

.toast {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 9px 12px;
  border: 1px solid rgba(69, 216, 255, 0.32);
  background: rgba(4, 20, 37, 0.96);
  color: #c5e6f6;
  font-size: 10px;
  line-height: 1.45;
  box-shadow: 0 10px 30px rgba(0, 0, 0, 0.35);
}

.toast-dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #45d8ff;
  flex: 0 0 auto;
}

.toast-error {
  border-color: rgba(255, 93, 115, 0.4);
  color: #ffc0c9;
}

.toast-error .toast-dot {
  background: #ff5d73;
}

.toast-success {
  border-color: rgba(69, 240, 178, 0.38);
  color: #a8efd5;
}

.toast-success .toast-dot {
  background: #45f0b2;
}

.toast-warning {
  border-color: rgba(255, 193, 92, 0.38);
  color: #ffd99a;
}

.toast-warning .toast-dot {
  background: #ffc15c;
}

.toast-enter-active,
.toast-leave-active {
  transition: opacity 0.2s, transform 0.2s;
}

.toast-enter-from,
.toast-leave-to {
  opacity: 0;
  transform: translateX(12px);
}

@keyframes blink {
  0%,
  100% {
    opacity: 1;
  }
  50% {
    opacity: 0.35;
  }
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

/* 响应式 */
@media (max-width: 1180px) {
  .topbar {
    grid-template-columns: minmax(300px, 1fr) auto;
    gap: 14px;
  }

  .identity {
    display: none;
  }

  .layout {
    grid-template-columns: 1fr;
  }

  .right-column {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    align-items: start;
  }

  .link-panel {
    grid-column: 1 / -1;
  }

  .threshold-panel {
    grid-column: 1 / -1;
  }
}

@media (max-width: 760px) {
  .app-shell {
    padding: 12px 12px 18px;
  }

  .topbar {
    grid-template-columns: 1fr;
    padding: 8px 4px 12px;
    gap: 10px;
  }

  .brand-mark {
    width: 46px;
    height: 46px;
  }

  .brand h1 {
    font-size: 20px;
    letter-spacing: 0.11em;
    white-space: normal;
  }

  .brand-sub {
    display: none;
  }

  .top-status {
    justify-content: flex-start;
    gap: 6px;
  }

  .time-chip {
    padding-left: 6px;
  }

  .mock-banner {
    align-items: flex-start;
    flex-wrap: wrap;
    gap: 8px;
  }

  .mock-banner p {
    flex-basis: 100%;
    order: 3;
  }

  .mock-code {
    margin-left: auto;
  }

  .layout {
    gap: 12px;
    margin-top: 12px;
  }

  .metrics-grid {
    grid-template-columns: 1fr;
  }

  .right-column {
    display: flex;
  }

  .range-row {
    flex-wrap: wrap;
  }

  .range-hint {
    display: none;
  }

  .chart-panel {
    padding: 13px 11px 3px;
  }

  .panel {
    padding-left: 13px;
    padding-right: 13px;
  }

  .threshold-inputs {
    grid-template-columns: minmax(0, 1fr) 10px minmax(0, 1fr);
  }

  .error-banner {
    align-items: flex-start;
    flex-wrap: wrap;
  }

  .error-banner .btn-ghost {
    margin-left: 38px;
  }

  .app-footer {
    flex-direction: column;
    gap: 5px;
  }

  .toast-stack {
    top: 12px;
    right: 12px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .status-chip.is-bad i,
  .mock-flag i,
  .mini-spinner {
    animation: none;
  }
}
</style>
