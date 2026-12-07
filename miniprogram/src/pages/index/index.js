const { getOverview, getHistory, setLed, setBuzzer, setThresholds } = require('../../api.js')
const { drawTrend, timeLabel } = require('./chart.js')

const METRICS = [
  { id: 'CurrentTemperature', name: '温度', unit: '°C', color: '#ffbe80', tone: 'warm' },
  { id: 'CurrentHumidity', name: '湿度', unit: '%RH', color: '#75e2dc', tone: 'cool' },
]
const LEDS = [
  { id: 'led_1', name: '红灯', tone: 'red' },
  { id: 'led_2', name: '绿灯', tone: 'green' },
  { id: 'led_3', name: '蓝灯', tone: 'blue' },
]
const BUZZER_MODES = ['关闭', '强制开启', '自动报警']
const LIMITS = [
  { id: 'temp_min', name: '温度下限', unit: '°C', max: 50 },
  { id: 'temp_threshold', name: '温度上限', unit: '°C', max: 50 },
  { id: 'humidity_min', name: '湿度下限', unit: '%RH', max: 100 },
  { id: 'humidity_max', name: '湿度上限', unit: '%RH', max: 100 },
]

function stateLabel(value) {
  if (value === true) return '开启'
  if (value === false) return '关闭'
  return '未知'
}

function formatMetric(metric, sample, now, staleAfter) {
  const time = sample && sample.time
  return {
    ...metric,
    value: sample && sample.available ? Number(sample.value).toFixed(1) : '—',
    time: time ? timeLabel(time, true) : '暂无采样',
    stale: Boolean(time && now - time > staleAfter * 1000),
  }
}

function makeDraft(values = {}) {
  const draft = {}
  for (const { id } of LIMITS) {
    draft[id] = values[id] == null ? '' : String(values[id])
  }
  return draft
}

function readLimits(draft) {
  const values = {}
  for (const { id, name, max } of LIMITS) {
    const input = draft[id].trim()
    const number = Number(input)
    if (!/^\d+(\.\d)?$/.test(input) || number > max) {
      throw new Error(`${name}请输入 0–${max} 之间的数值，最多一位小数。`)
    }
    values[id] = number
  }
  if (values.temp_min > values.temp_threshold || values.humidity_min > values.humidity_max) {
    throw new Error('温度或湿度下限不能高于对应的上限。')
  }
  return values
}

Page({
  data: {
    deviceName: '',
    status: '正在连接',
    statusTone: 'idle',
    mock: false,
    reportedTime: '',
    metrics: METRICS.map((metric) => formatMetric(metric)),
    metricIndex: 0,
    ranges: [15, 30, 60],
    minutes: 30,
    historyLoading: true,
    historyError: '',
    pointCount: 0,
    leds: LEDS.map((led) => ({ ...led, value: null, label: '未知' })),
    buzzerMode: null,
    buzzerModes: BUZZER_MODES,
    buzzerState: '状态未知',
    limits: LIMITS,
    draft: makeDraft(),
    editing: false,
    canControl: false,
    busy: false,
    feedback: '',
    feedbackError: false,
    error: '',
  },

  onShow() {
    this.visible = true
    this.refresh()
    this.loadHistory()
    this.timer = setInterval(() => {
      if (!this.data.busy && !this.readPending) this.refresh()
    }, 5000)
  },

  onReady() {
    wx.createSelectorQuery().select('#trend').fields({ node: true, size: true }).exec(([canvas]) => {
      if (!canvas || !canvas.node || !canvas.width || !canvas.height) return
      const { node, width, height } = canvas
      const dpr = wx.getWindowInfo().pixelRatio
      node.width = Math.round(width * dpr)
      node.height = Math.round(height * dpr)
      const ctx = node.getContext('2d')
      ctx.scale(dpr, dpr)
      this.canvas = { ctx, width, height }
      this.renderTrend()
    })
  },

  onHide() {
    this.visible = false
    clearInterval(this.timer)
  },

  onUnload() {
    this.onHide()
    this.canvas = null
  },

  async onPullDownRefresh() {
    try {
      await Promise.all([this.data.busy ? null : this.refresh(), this.loadHistory()])
    } finally {
      wx.stopPullDownRefresh()
    }
  },

  async refresh() {
    if (this.readPending) return this.readPending
    this.readPending = this.readOverview()
    try {
      return await this.readPending
    } finally {
      this.readPending = null
    }
  },

  async readOverview() {
    try {
      const overview = await getOverview()
      if (!this.visible) return
      const { device, controls, sensors } = overview
      this.controls = controls
      this.latestSensors = sensors
      this.clockOffset = overview.server_time - Date.now()
      this.setData({
        deviceName: overview.device_name,
        mock: overview.mock,
        status: { live: '近期有上报', stale: '上报已过期', no_data: '暂无设备数据' }[device.status] || '状态未知',
        statusTone: device.status === 'live' ? 'live' : 'idle',
        reportedTime: device.last_report_time ? timeLabel(device.last_report_time, true) : '',
        metrics: METRICS.map((metric) => formatMetric(metric, sensors[metric.id], overview.server_time, device.stale_after_seconds)),
        leds: LEDS.map((led) => ({ ...led, value: controls.leds[led.id], label: stateLabel(controls.leds[led.id]) })),
        buzzerMode: controls.buzzer_mode,
        buzzerState: controls.buzzer_active === null ? '状态未知' : controls.buzzer_active ? '正在鸣响' : '静音',
        canControl: device.status === 'live',
        draft: this.data.editing ? this.data.draft : makeDraft(controls.thresholds),
        error: '',
      })
      this.appendLatest()
      this.renderTrend()
      return controls
    } catch (error) {
      if (this.visible) this.setData({ error: error.message, canControl: false, status: '连接失败', statusTone: 'idle' })
    }
  },

  async loadHistory() {
    const revision = (this.historyRevision || 0) + 1
    this.historyRevision = revision
    this.history = null
    this.setData({ historyLoading: true, historyError: '', pointCount: 0 })
    this.renderTrend()
    try {
      const result = await getHistory(this.data.minutes)
      if (!this.visible || revision !== this.historyRevision) return
      this.history = result.series
      this.clockOffset = result.end_time - Date.now()
      this.setData({ historyLoading: false })
      this.appendLatest()
      this.renderTrend()
    } catch (error) {
      if (!this.visible || revision !== this.historyRevision) return
      this.setData({ historyError: error.message, historyLoading: false })
    }
  },

  appendLatest() {
    if (!this.history || !this.latestSensors) return
    const cutOff = Date.now() + (this.clockOffset || 0) - this.data.minutes * 60000
    for (const { id } of METRICS) {
      const history = this.history[id].filter((point) => point.time >= cutOff)
      const { available, value, time } = this.latestSensors[id]
      const latest = history[history.length - 1]
      if (available && time >= cutOff && (!latest || time > latest.time)) history.push({ time, value })
      this.history[id] = history
    }
  },

  renderTrend() {
    const metric = METRICS[this.data.metricIndex]
    const end = Date.now() + (this.clockOffset || 0)
    const start = end - this.data.minutes * 60000
    const points = this.history ? this.history[metric.id].filter((point) => point.time >= start && point.time <= end) : []
    this.setData({ pointCount: points.length })
    if (!this.canvas) return
    const { ctx, width, height } = this.canvas
    drawTrend(ctx, width, height, points, start, end, metric.color)
  },

  selectMetric(event) {
    this.setData({ metricIndex: Number(event.currentTarget.dataset.index) })
    this.renderTrend()
  },

  selectRange(event) {
    const minutes = Number(event.currentTarget.dataset.minutes)
    if (minutes === this.data.minutes) return
    this.setData({ minutes })
    return this.loadHistory()
  },

  toggleLed(event) {
    const { id } = event.currentTarget.dataset
    const led = this.data.leds.find((item) => item.id === id)
    if (!led || typeof led.value !== 'boolean') return
    const target = !led.value
    return this.runCommand(led.name, () => setLed(id, target), (controls) => controls.leds[id] === target)
  },

  changeBuzzer(event) {
    const mode = Number(event.detail.value)
    if (mode === this.data.buzzerMode) return
    return this.runCommand('蜂鸣器', () => setBuzzer(mode), (controls) => controls.buzzer_mode === mode)
  },

  editLimit(event) {
    const { id } = event.currentTarget.dataset
    this.setData({ [`draft.${id}`]: event.detail.value, editing: true })
  },

  resetLimits() {
    const thresholds = this.controls && this.controls.thresholds
    this.setData({ draft: makeDraft(thresholds), editing: false })
  },

  saveLimits() {
    let values
    try {
      values = readLimits(this.data.draft)
    } catch (error) {
      this.setData({ feedback: error.message, feedbackError: true })
      return
    }
    return this.runCommand('报警阈值', () => setThresholds(values), (controls) => (
      LIMITS.every(({ id }) => controls.thresholds[id] != null && Math.abs(controls.thresholds[id] - values[id]) < 0.05)
    ), () => this.resetLimits())
  },

  async runCommand(label, send, matches, onConfirmed) {
    if (!this.data.canControl || this.data.busy) return
    this.setData({ busy: true, feedback: `${label}正在等待设备回执…`, feedbackError: false })
    try {
      if (this.readPending) await this.readPending
      const result = await send()
      if (!this.visible) return
      this.setData({ feedback: `${label}已回执，正在核对属性回报…` })
      const deadline = Date.now() + (result.timeout_seconds || 10) * 1000
      do {
        const controls = await this.refresh()
        if (!this.visible) return
        if (controls && matches(controls)) {
          if (onConfirmed) onConfirmed()
          this.setData({ feedback: `${label}状态已确认。` })
          return
        }
        if (Date.now() >= deadline) break
        await new Promise((resolve) => setTimeout(resolve, 1000))
      } while (this.visible)
      if (this.visible) this.setData({ feedback: `${label}等待属性回报超时。`, feedbackError: true })
    } catch (error) {
      if (this.visible) this.setData({ feedback: error.message, feedbackError: true })
    } finally {
      this.setData({ busy: false, ...(this.visible ? {} : { feedback: '' }) })
    }
  },
})
