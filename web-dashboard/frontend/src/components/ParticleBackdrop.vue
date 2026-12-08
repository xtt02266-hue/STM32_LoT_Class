<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'

const canvasRef = ref(null)
let rafId = 0
let resizeHandler = null
let visibilityHandler = null

/* 终末地浅色战术几何底纹：缓慢漂移的精密十字准星、菱形锚点与工程坐标刻度（克制低对比，不抢数据） */
onMounted(() => {
  const canvas = canvasRef.value
  if (!canvas) return
  const ctx = canvas.getContext('2d')
  if (!ctx) return

  const reduceMotion =
    typeof window.matchMedia === 'function' &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches

  let width = 0
  let height = 0
  let dpr = 1
  let markers = []

  function seed() {
    const count = Math.max(18, Math.min(42, Math.round((width * height) / 42000)))
    markers = Array.from({ length: count }, (_, i) => ({
      x: Math.random() * width,
      y: Math.random() * height,
      vx: (Math.random() - 0.5) * 0.14,
      vy: -(0.06 + Math.random() * 0.16),
      kind: i % 5 === 0 ? 'diamond' : i % 3 === 0 ? 'square' : 'cross',
      size: i % 5 === 0 ? 5.5 : 4.2,
      accent: i % 7 === 0,
      phase: Math.random() * Math.PI * 2,
    }))
  }

  function resize() {
    width = window.innerWidth
    height = window.innerHeight
    dpr = Math.min(window.devicePixelRatio || 1, 2)
    canvas.width = Math.floor(width * dpr)
    canvas.height = Math.floor(height * dpr)
    canvas.style.width = `${width}px`
    canvas.style.height = `${height}px`
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    if (!markers.length) seed()
    if (reduceMotion) drawFrame(0)
  }

  function drawFrame(tick) {
    ctx.clearRect(0, 0, width, height)

    // 1. 静态建筑角落坐标十字（每 200px 一个微弱校准十字）
    ctx.strokeStyle = 'rgba(17, 19, 23, 0.09)'
    ctx.lineWidth = 1
    for (let x = 80; x < width; x += 200) {
      for (let y = 80; y < height; y += 200) {
        ctx.beginPath()
        ctx.moveTo(x - 4, y)
        ctx.lineTo(x + 4, y)
        ctx.moveTo(x, y - 4)
        ctx.lineTo(x, y + 4)
        ctx.stroke()
      }
    }

    // 2. 极轻漂浮战术几何微标
    for (const m of markers) {
      if (!reduceMotion) {
        m.x += m.vx
        m.y += m.vy
        if (m.y < -16) {
          m.y = height + 16
          m.x = Math.random() * width
        }
        if (m.x < -16) m.x = width + 16
        if (m.x > width + 16) m.x = -16
      }

      const pulse = 0.55 + 0.45 * Math.sin(tick * 0.001 + m.phase)
      if (m.accent) {
        ctx.fillStyle = `rgba(210, 188, 0, ${(0.24 * pulse).toFixed(3)})`
        ctx.strokeStyle = `rgba(17, 19, 23, ${(0.14 * pulse).toFixed(3)})`
      } else {
        ctx.fillStyle = `rgba(17, 19, 23, ${(0.11 * pulse).toFixed(3)})`
        ctx.strokeStyle = `rgba(17, 19, 23, ${(0.12 * pulse).toFixed(3)})`
      }
      ctx.lineWidth = 1

      if (m.kind === 'cross') {
        ctx.beginPath()
        ctx.moveTo(m.x - m.size, m.y)
        ctx.lineTo(m.x + m.size, m.y)
        ctx.moveTo(m.x, m.y - m.size)
        ctx.lineTo(m.x, m.y + m.size)
        ctx.stroke()
      } else if (m.kind === 'diamond') {
        ctx.beginPath()
        ctx.moveTo(m.x, m.y - m.size)
        ctx.lineTo(m.x + m.size, m.y)
        ctx.lineTo(m.x, m.y + m.size)
        ctx.lineTo(m.x - m.size, m.y)
        ctx.closePath()
        if (m.accent) ctx.fill()
        ctx.stroke()
      } else {
        ctx.strokeRect(m.x - m.size * 0.7, m.y - m.size * 0.7, m.size * 1.4, m.size * 1.4)
      }
    }
  }

  function loop(tick) {
    if (!document.hidden) drawFrame(tick)
    rafId = window.requestAnimationFrame(loop)
  }

  resize()
  if (reduceMotion) {
    drawFrame(0)
  } else {
    rafId = window.requestAnimationFrame(loop)
  }

  resizeHandler = () => resize()
  visibilityHandler = () => {
    if (!document.hidden && !reduceMotion && !rafId) {
      rafId = window.requestAnimationFrame(loop)
    }
  }
  window.addEventListener('resize', resizeHandler, { passive: true })
  document.addEventListener('visibilitychange', visibilityHandler)
})

onBeforeUnmount(() => {
  if (rafId) {
    window.cancelAnimationFrame(rafId)
    rafId = 0
  }
  if (resizeHandler) window.removeEventListener('resize', resizeHandler)
  if (visibilityHandler) document.removeEventListener('visibilitychange', visibilityHandler)
})
</script>

<template>
  <canvas ref="canvasRef" class="tactical-canvas" aria-hidden="true"></canvas>
</template>

<style scoped>
.tactical-canvas {
  position: fixed;
  inset: 0;
  z-index: 0;
  pointer-events: none;
}
</style>
