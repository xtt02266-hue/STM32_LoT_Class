const BASE = import.meta.env.VITE_API_BASE || ''

export class ApiError extends Error {
  constructor(message, status = 0, payload = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.payload = payload
  }
}

async function request(path, { method = 'GET', body, timeout = 12000 } = {}) {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeout)
  try {
    const response = await fetch(`${BASE}${path}`, {
      method,
      headers: body === undefined ? { Accept: 'application/json' } : { Accept: 'application/json', 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: controller.signal,
    })
    let payload = null
    try {
      payload = await response.json()
    } catch {
      payload = null
    }
    if (!response.ok) {
      const message =
        payload?.error?.message ||
        (typeof payload?.detail === 'string' ? payload.detail : payload?.detail?.message) ||
        `请求失败（HTTP ${response.status}）`
      throw new ApiError(message, response.status, payload)
    }
    return payload
  } catch (error) {
    if (error instanceof ApiError) throw error
    if (error.name === 'AbortError') {
      throw new ApiError('请求超时，请检查后端服务或网络连接。')
    }
    throw new ApiError('无法连接后端服务，请确认 FastAPI 已启动。')
  } finally {
    clearTimeout(timer)
  }
}

export const api = {
  health: () => request('/api/health', { timeout: 8000 }),
  overview: () => request('/api/overview', { timeout: 12000 }),
  history: (minutes = 30) => request(`/api/history?minutes=${encodeURIComponent(minutes)}`, { timeout: 30000 }),
  setLed: (identifier, value) =>
    request(`/api/control/led/${identifier}`, {
      method: 'POST',
      body: { value },
      timeout: 30000,
    }),
  setBuzzer: (mode) =>
    request('/api/control/buzzer', {
      method: 'POST',
      body: { mode },
      timeout: 30000,
    }),
  setThresholds: (values) =>
    request('/api/control/thresholds', {
      method: 'POST',
      body: values,
      timeout: 30000,
    }),
}
