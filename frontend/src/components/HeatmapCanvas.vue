<template>
  <div class="heatmap-shell">
    <canvas ref="canvas" @mousemove="onMove" @mouseleave="clearHover" @mousedown="startDrag" @click="selectHover" @wheel.prevent="onWheel" />
    <div v-if="hover" class="tooltip" :style="tooltipStyle">
      <strong>Chunk {{ hover.x }}, {{ hover.z }}</strong>
      <span>Score {{ fmt(hover.score) }} · entities {{ fmt(hover.entities) }} · BE {{ fmt(hover.block_entities) }}</span>
      <span>Blocks X {{ hover.block_min_x }}..{{ hover.block_min_x + 15 }}, Z {{ hover.block_min_z }}..{{ hover.block_min_z + 15 }}</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import type { ChunkInfo, DimensionInfo, PlayerInfo } from '@/types'
import { fmt } from '@/utils/format'

const props = defineProps<{
  dimension: DimensionInfo | null
  metric: keyof ChunkInfo
  players: PlayerInfo[]
  livePositions: Array<Record<string, any>>
}>()
const emit = defineEmits<{ select: [chunk: ChunkInfo | null] }>()

const canvas = ref<HTMLCanvasElement | null>(null)
const hover = ref<ChunkInfo | null>(null)
const tooltip = ref({ x: 0, y: 0 })
const selected = ref<ChunkInfo | null>(null)
const view = ref({ tile: 8, offsetX: 0, offsetY: 0, fitted: '' })
let dragging = false
let lastMouse: { x: number; y: number } | null = null

const tooltipStyle = computed(() => ({ left: `${tooltip.value.x + 16}px`, top: `${tooltip.value.y + 16}px` }))
const chunkIndex = computed(() => new Map((props.dimension?.chunks || []).map((c) => [`${c.x},${c.z}`, c])))

function resize() {
  const node = canvas.value
  const rect = node?.parentElement?.getBoundingClientRect()
  if (!node || !rect) return { w: 1, h: 1 }
  const dpr = window.devicePixelRatio || 1
  node.width = Math.floor(rect.width * dpr)
  node.height = Math.floor(rect.height * dpr)
  node.style.width = `${rect.width}px`
  node.style.height = `${rect.height}px`
  const ctx = node.getContext('2d')
  ctx?.setTransform(dpr, 0, 0, dpr, 0, 0)
  return { w: rect.width, h: rect.height }
}

function fit() {
  const dim = props.dimension
  if (!dim || view.value.fitted === dim.id) return
  const rect = resize()
  const b = dim.bounds
  if (b.min_x === null || b.max_x === null || b.min_z === null || b.max_z === null) return
  const width = Math.max(1, b.max_x - b.min_x + 1)
  const height = Math.max(1, b.max_z - b.min_z + 1)
  const tile = Math.max(2, Math.min(30, Math.min((rect.w - 80) / width, (rect.h - 80) / height)))
  view.value = { tile, offsetX: 40 - b.min_x * tile, offsetY: 40 - b.min_z * tile, fitted: dim.id }
}

function maxMetric(chunks: ChunkInfo[]) {
  const values = chunks.map((c) => Number(c[props.metric] || 0)).filter((v) => v > 0).sort((a, b) => a - b)
  return Math.max(1, values[Math.floor(values.length * 0.95)] || values.at(-1) || 1)
}

function colorFor(value: number, max: number) {
  if (value <= 0) return 'rgba(30, 41, 59, .38)'
  const t = Math.min(1, Math.log1p(value) / Math.log1p(max))
  if (t < .28) return `rgba(34, 197, 94, ${.35 + t})`
  if (t < .52) return `rgba(234, 179, 8, ${.35 + t})`
  if (t < .76) return `rgba(249, 115, 22, ${.35 + t})`
  return `rgba(225, 29, 72, ${.55 + t * .45})`
}

function draw() {
  fit()
  const node = canvas.value
  const ctx = node?.getContext('2d')
  const dim = props.dimension
  if (!node || !ctx || !dim) return
  const rect = resize()
  ctx.clearRect(0, 0, rect.w, rect.h)
  const chunks = dim.chunks || []
  const max = maxMetric(chunks)
  for (const chunk of chunks) {
    const x = chunk.x * view.value.tile + view.value.offsetX
    const z = chunk.z * view.value.tile + view.value.offsetY
    const size = Math.max(1, view.value.tile - .5)
    if (x + size < 0 || z + size < 0 || x > rect.w || z > rect.h) continue
    ctx.fillStyle = colorFor(Number(chunk[props.metric] || 0), max)
    ctx.fillRect(x, z, size, size)
  }
  drawPlayers(ctx)
  if (hover.value) outline(ctx, hover.value, '#f8fafc', 2)
  if (selected.value) outline(ctx, selected.value, '#38bdf8', 3)
}

function drawPlayers(ctx: CanvasRenderingContext2D) {
  const live = new Map(props.livePositions.map((p) => [p.name, p]))
  for (const player of props.players) {
    const livePos = live.get(player.name)
    const saved = player.saved || {}
    const pos = livePos?.x !== undefined ? { ...saved, ...livePos } : saved
    if (pos.dimension !== props.dimension?.id || pos.x === undefined || pos.z === undefined) continue
    const cx = Math.floor(Number(pos.x) / 16)
    const cz = Math.floor(Number(pos.z) / 16)
    const x = cx * view.value.tile + view.value.offsetX + view.value.tile / 2
    const z = cz * view.value.tile + view.value.offsetY + view.value.tile / 2
    ctx.fillStyle = livePos ? '#22c55e' : '#38bdf8'
    ctx.strokeStyle = '#020617'
    ctx.lineWidth = 2
    ctx.beginPath(); ctx.arc(x, z, 5, 0, Math.PI * 2); ctx.fill(); ctx.stroke()
    ctx.fillStyle = '#e5eefc'; ctx.font = '12px Inter'; ctx.fillText(player.name, x + 7, z - 7)
  }
}

function outline(ctx: CanvasRenderingContext2D, chunk: ChunkInfo, color: string, width: number) {
  ctx.strokeStyle = color; ctx.lineWidth = width
  ctx.strokeRect(chunk.x * view.value.tile + view.value.offsetX - 1, chunk.z * view.value.tile + view.value.offsetY - 1, view.value.tile + 1, view.value.tile + 1)
}

function screenToChunk(event: MouseEvent) {
  const rect = canvas.value!.getBoundingClientRect()
  const x = event.clientX - rect.left
  const y = event.clientY - rect.top
  return { x, y, cx: Math.floor((x - view.value.offsetX) / view.value.tile), cz: Math.floor((y - view.value.offsetY) / view.value.tile) }
}

function onMove(event: MouseEvent) {
  if (dragging && lastMouse) {
    view.value.offsetX += event.clientX - lastMouse.x
    view.value.offsetY += event.clientY - lastMouse.y
    lastMouse = { x: event.clientX, y: event.clientY }
    draw(); return
  }
  const pos = screenToChunk(event)
  tooltip.value = { x: pos.x, y: pos.y }
  hover.value = chunkIndex.value.get(`${pos.cx},${pos.cz}`) || null
  draw()
}
function clearHover() { hover.value = null; draw() }
function startDrag(event: MouseEvent) { dragging = true; lastMouse = { x: event.clientX, y: event.clientY } }
function stopDrag() { dragging = false; lastMouse = null }
function selectHover() { selected.value = hover.value; emit('select', selected.value); draw() }
function onWheel(event: WheelEvent) {
  const rect = canvas.value!.getBoundingClientRect()
  const mx = event.clientX - rect.left
  const my = event.clientY - rect.top
  const beforeX = (mx - view.value.offsetX) / view.value.tile
  const beforeY = (my - view.value.offsetY) / view.value.tile
  const factor = event.deltaY < 0 ? 1.18 : .85
  view.value.tile = Math.max(1.4, Math.min(64, view.value.tile * factor))
  view.value.offsetX = mx - beforeX * view.value.tile
  view.value.offsetY = my - beforeY * view.value.tile
  draw()
}

onMounted(() => { window.addEventListener('mouseup', stopDrag); window.addEventListener('resize', draw); nextTick(draw) })
onUnmounted(() => { window.removeEventListener('mouseup', stopDrag); window.removeEventListener('resize', draw) })
watch(() => [props.dimension?.id, props.metric, props.players, props.livePositions], () => { view.value.fitted = ''; nextTick(draw) }, { deep: true })
</script>
