<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'

const canvasRef = ref(null)
let rafId = 0
let resizeHandler = null
let visibilityHandler = null

/* 求索泰拉 × 莱茵生命极简底纹：角落渐隐三角点阵 + 细校准十字 + 极轻旋转线框菱形（纯黑白灰与极微酸榄点缀） */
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
  let drifters = []

  function seed() {
    drifters = Array.from({ length: 14 }, (_, i) => ({
      x: Math.random() * width,
      y: Math.random() * height,
      vx: (Math.random() - 0.5) * 0.1,
      vy: -(0.04 + Math.random() * 0.1),
      size: i % 4 === 0 ? 5.5 : 3.2,
      isLime: i % 6 === 0,
      phase: Math.random() * Math.PI * 2,
    }))
  }

  function drawTriangularDots(originX, originY, dirX, dirY, cols, step) {
    for (let r = 0; r < cols; r++) {
      for (let c = 0; c < cols - r; c++) {
        const fade = 1 - (r + c) / cols
        if (fade <= 0.08) continue
        const x = originX + dirX * c * step
        const y = originY + dirY * r * step
        ctx.fillStyle = `rgba(236, 235, 230, ${(fade * 0.12).toFixed(3)})`
        ctx.beginPath()
        ctx.arc(x, y, 1.4, 0, Math.PI * 2)
        ctx.fill()
      }
    }
  }

  function drawFrame(tick) {
    ctx.clearRect(0, 0, width, height)

    // 1. 求索泰拉标志性双角渐隐三角点阵
    const dotCols = width < 760 ? 5 : 8
    drawTriangularDots(22, 22, 1, 1, dotCols, 18)
    drawTriangularDots(width - 22, height - 22, -1, -1, dotCols, 18)

    // 2. 极轻静态坐标校准十字
    ctx.strokeStyle = 'rgba(236, 235, 230, 0.055)'
    ctx.lineWidth = 1
    for (let x = 112; x < width; x += 280) {
      for (let y = 112; y < height; y += 280) {
        ctx.beginPath()
        ctx.moveTo(x - 4, y)
        ctx.lineTo(x + 4, y)
        ctx.moveTo(x, y - 4)
        ctx.lineTo(x, y + 4)
        ctx.stroke()
      }
    }

    // 3. 极克制缓慢漂移线框方点与菱形
    for (const d of drifters) {
      if (!reduceMotion) {
        d.x += d.vx
        d.y += d.vy
        if (d.y < -16) {
          d.y = height + 16
          d.x = Math.random() * width
        }
        if (d.x < -16) d.x = width + 16
        if (d.x > width + 16) d.x = -16
      }
      const pulse = 0.45 + 0.55 * Math.sin(tick * 0.0008 + d.phase)
      ctx.strokeStyle = d.isLime
        ? `rgba(189, 209, 59, ${(0.22 * pulse).toFixed(3)})`
        : `rgba(236, 235, 230, ${(0.1 * pulse).toFixed(3)})`
      ctx.lineWidth = 1
      ctx.beginPath()
      ctx.moveTo(d.x, d.y - d.size)
      ctx.lineTo(d.x + d.size, d.y)
      ctx.lineTo(d.x, d.y + d.size)
      ctx.lineTo(d.x - d.size, d.y)
      ctx.closePath()
      ctx.stroke()
    }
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
    if (!drifters.length) seed()
    if (reduceMotion) drawFrame(0)
  }

  function loop(tick) {
    if (!document.hidden) drawFrame(tick)
    rafId = window.requestAnimationFrame(loop)
  }

  resize()
  if (!reduceMotion) {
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
  <canvas ref="canvasRef" class="terra-canvas" aria-hidden="true"></canvas>
</template>

<style scoped>
.terra-canvas {
  position: fixed;
  inset: 0;
  z-index: 0;
  pointer-events: none;
}
</style>
