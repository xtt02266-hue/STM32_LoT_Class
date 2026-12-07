function timeLabel(time, includeSeconds = false) {
  const date = new Date(time)
  const parts = [date.getHours(), date.getMinutes(), date.getSeconds()]
  return parts.slice(0, includeSeconds ? 3 : 2).map((part) => String(part).padStart(2, '0')).join(':')
}

function drawTrend(ctx, width, height, points, start, end, color) {
  ctx.clearRect(0, 0, width, height)
  if (!points.length || end <= start) return

  const plot = { left: 37, right: width - 12, top: 12, bottom: height - 28 }
  const values = points.map((point) => point.value)
  const min = Math.floor(Math.min(...values)) - 1
  const max = Math.ceil(Math.max(...values)) + 1
  const x = (time) => plot.left + (time - start) / (end - start) * (plot.right - plot.left)
  const y = (value) => plot.bottom - (value - min) / (max - min) * (plot.bottom - plot.top)

  ctx.font = '11px sans-serif'
  ctx.fillStyle = '#9badc1'
  ctx.strokeStyle = '#283c54'
  ctx.lineWidth = 1
  for (let row = 0; row <= 3; row += 1) {
    const value = max - (max - min) * row / 3
    const lineY = y(value)
    ctx.textAlign = 'right'
    ctx.textBaseline = 'middle'
    ctx.fillText(Number(value.toFixed(1)).toString(), plot.left - 8, lineY)
    ctx.beginPath()
    ctx.moveTo(plot.left, lineY)
    ctx.lineTo(plot.right, lineY)
    ctx.stroke()
  }
  ctx.textBaseline = 'top'
  for (let column = 0; column <= 2; column += 1) {
    const time = start + (end - start) * column / 2
    ctx.textAlign = ['left', 'center', 'right'][column]
    ctx.fillText(timeLabel(time), x(time), plot.bottom + 10)
  }

  ctx.beginPath()
  let previous
  for (const point of points) {
    if (previous && point.time - previous.time <= 30000) {
      ctx.lineTo(x(point.time), y(point.value))
    } else {
      ctx.moveTo(x(point.time), y(point.value))
    }
    previous = point
  }
  ctx.strokeStyle = color
  ctx.lineWidth = 2
  ctx.stroke()
  ctx.fillStyle = color
  for (let i = 0; i < points.length; i += 1) {
    const point = points[i]
    const before = points[i - 1]
    const after = points[i + 1]
    if (before && after && point.time - before.time <= 30000 && after.time - point.time <= 30000) continue
    ctx.beginPath()
    ctx.arc(x(point.time), y(point.value), 2.5, 0, 2 * Math.PI)
    ctx.fill()
  }
}

module.exports = { drawTrend, timeLabel }
