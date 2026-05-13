<template>
  <div class="chart-box">
    <canvas ref="canvas" />
    <div v-if="!series.some((item) => item.points.length)" class="chart-empty">Недостаточно данных для графика</div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, onUnmounted, onUpdated, ref } from 'vue'

const props = defineProps<{
  series: Array<{ name: string; color: string; points: Array<{ x: number; y: number | null }> }>
  min?: number
  max?: number
}>()

const canvas = ref<HTMLCanvasElement | null>(null)

function draw() {
  const node = canvas.value
  if (!node) return
  const rect = node.parentElement?.getBoundingClientRect()
  if (!rect) return
  const dpr = window.devicePixelRatio || 1
  node.width = Math.floor(rect.width * dpr)
  node.height = Math.floor(rect.height * dpr)
  node.style.width = `${rect.width}px`
  node.style.height = `${rect.height}px`
  const ctx = node.getContext('2d')
  if (!ctx) return
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
  ctx.clearRect(0, 0, rect.width, rect.height)
  const pad = { l: 42, r: 16, t: 20, b: 34 }
  const plotW = Math.max(1, rect.width - pad.l - pad.r)
  const plotH = Math.max(1, rect.height - pad.t - pad.b)
  const all = props.series.flatMap((s) => s.points.filter((p) => p.y !== null)) as Array<{ x: number; y: number }>
  if (!all.length) return
  const minX = Math.min(...all.map((p) => p.x))
  const maxX = Math.max(...all.map((p) => p.x)) || minX + 1
  const values = all.map((p) => p.y)
  const minY = props.min ?? Math.min(...values)
  const maxY = props.max ?? Math.max(...values)
  const yRange = Math.max(1, maxY - minY)
  ctx.strokeStyle = 'rgba(148, 163, 184, .18)'
  ctx.lineWidth = 1
  ctx.font = '12px Inter, sans-serif'
  ctx.fillStyle = 'rgba(203, 213, 225, .72)'
  for (let i = 0; i <= 4; i++) {
    const y = pad.t + (plotH / 4) * i
    ctx.beginPath(); ctx.moveTo(pad.l, y); ctx.lineTo(rect.width - pad.r, y); ctx.stroke()
    const label = (maxY - (yRange / 4) * i).toFixed(0)
    ctx.fillText(label, 6, y + 4)
  }
  const toX = (x: number) => pad.l + ((x - minX) / Math.max(1, maxX - minX)) * plotW
  const toY = (y: number) => pad.t + (1 - (y - minY) / yRange) * plotH
  for (const item of props.series) {
    const pts = item.points.filter((p) => p.y !== null) as Array<{ x: number; y: number }>
    if (!pts.length) continue
    ctx.strokeStyle = item.color
    ctx.lineWidth = 2
    ctx.beginPath()
    pts.forEach((p, idx) => {
      const x = toX(p.x), y = toY(p.y)
      if (idx === 0) ctx.moveTo(x, y)
      else ctx.lineTo(x, y)
    })
    ctx.stroke()
  }
  let lx = pad.l
  for (const item of props.series) {
    ctx.fillStyle = item.color
    ctx.fillRect(lx, rect.height - 20, 10, 10)
    ctx.fillStyle = 'rgba(226, 232, 240, .86)'
    ctx.fillText(item.name, lx + 14, rect.height - 11)
    lx += ctx.measureText(item.name).width + 34
  }
}

onMounted(() => { draw(); window.addEventListener('resize', draw) })
onUnmounted(() => window.removeEventListener('resize', draw))
onUpdated(draw)
</script>
