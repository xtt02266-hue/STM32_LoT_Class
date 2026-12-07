const { apiBase } = require('./config.js')

function request(path, options = {}) {
  return new Promise((resolve, reject) => {
    wx.request({
      url: apiBase.replace(/\/+$/, '') + path,
      method: options.method || 'GET',
      data: options.data,
      timeout: options.timeout || 10000,
      success({ statusCode, data }) {
        if (statusCode >= 200 && statusCode < 300 && data && data.ok) {
          resolve(data)
          return
        }
        const message = data && (data.message || (data.error && data.error.message))
        reject(new Error(message || `请求失败（HTTP ${statusCode}）`))
      },
      fail() {
        reject(new Error('连接后端失败，请检查服务地址和网络。'))
      },
    })
  })
}

function sendCommand(path, data) {
  return request(path, {
    method: 'POST',
    data,
    timeout: 30000,
  })
}

module.exports = {
  getOverview: () => request('/api/overview'),
  getHistory: (minutes) => request(`/api/history?minutes=${minutes}`, { timeout: 45000 }),
  setLed: (id, value) => sendCommand(`/api/control/led/${id}`, { value }),
  setBuzzer: (mode) => sendCommand('/api/control/buzzer', { mode }),
  setThresholds: (values) => sendCommand('/api/control/thresholds', values),
}
