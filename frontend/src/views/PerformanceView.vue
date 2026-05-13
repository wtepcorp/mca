<template>
  <section class="view grid">
    <div class="grid cards-grid">
      <MetricCard title="TPS min" :value="fmt(tps.min, 2)" unit="ticks/s" :description="def('tps')" :tone="tpsTone" />
      <MetricCard title="MSPT" :value="fmt(currentMspt, 1)" unit="ms/tick" :description="def('mspt')" :tone="msptTone" />
      <MetricCard title="Web RPS" :value="fmt(requests.rps_60s, 2)" unit="req/s" :description="def('web_rps')" />
      <MetricCard title="Load 1m" :value="fmt(loadavg['1m'], 2)" unit="load" :description="def('load_1m')" />
      <MetricCard title="RAM" :value="fmt(memory.used_percent, 1)" unit="%" :description="def('memory_used')" />
      <MetricCard title="Java RSS" :value="fmt(java.rss_gb, 2)" unit="GB" :description="def('java_rss')" />
    </div>

    <div class="grid two-col">
      <div class="panel">
        <div class="panel-head"><h2>TPS</h2><span class="muted">Minecraft tick rate</span></div>
        <LineChart :series="tpsSeries" :min="0" :max="20" />
      </div>
      <div class="panel">
        <div class="panel-head"><h2>MSPT и Web RPS</h2><span class="muted">tick cost / dashboard traffic</span></div>
        <LineChart :series="msptWebSeries" :min="0" />
      </div>
      <div class="panel">
        <div class="panel-head"><h2>Система</h2><span class="muted">/proc</span></div>
        <LineChart :series="systemSeries" :min="0" />
      </div>
      <div class="panel">
        <div class="panel-head"><h2>RCON raw</h2><span class="muted">{{ tps.command || 'нет команды' }}</span></div>
        <pre class="code-block">{{ tps.raw || summary?.live?.error || 'RCON пока не вернул TPS.' }}</pre>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, inject, type ComputedRef } from 'vue'
import LineChart from '@/components/LineChart.vue'
import MetricCard from '@/components/MetricCard.vue'
import type { DashboardSummary, HistoryResponse, MetricDefinition } from '@/types'
import { fmt } from '@/utils/format'

const state = inject('dashboardState') as { summary: DashboardSummary | null; history: HistoryResponse | null }
const metricDefs = inject('metricDefs') as ComputedRef<Record<string, MetricDefinition>>
const summary = computed(() => state.summary)
const points = computed(() => state.history?.points ?? [])
const tps = computed(() => (summary.value?.live?.tps ?? {}) as Record<string, any>)
const requests = computed(() => (summary.value?.service?.requests ?? {}) as Record<string, any>)
const loadavg = computed(() => (summary.value?.system?.loadavg ?? {}) as Record<string, any>)
const memory = computed(() => (summary.value?.system?.memory ?? {}) as Record<string, any>)
const java = computed(() => (summary.value?.system?.minecraft_process ?? {}) as Record<string, any>)
const currentMspt = computed(() => points.value.at(-1)?.mspt ?? null)
const tpsTone = computed(() => tps.value.min === null || tps.value.min === undefined ? '' : Number(tps.value.min) >= 19 ? 'good' : Number(tps.value.min) >= 16 ? 'warn' : 'bad')
const msptTone = computed(() => currentMspt.value === null ? '' : currentMspt.value <= 50 ? 'good' : currentMspt.value <= 75 ? 'warn' : 'bad')
const tpsSeries = computed(() => [
  { name: 'TPS min', color: '#22c55e', points: points.value.map((p) => ({ x: p.epoch, y: p.tps_min })) },
  { name: 'TPS avg', color: '#38bdf8', points: points.value.map((p) => ({ x: p.epoch, y: p.tps_avg })) },
])
const msptWebSeries = computed(() => [
  { name: 'MSPT', color: '#f97316', points: points.value.map((p) => ({ x: p.epoch, y: p.mspt })) },
  { name: 'Web RPS', color: '#a78bfa', points: points.value.map((p) => ({ x: p.epoch, y: p.web_rps_60s })) },
])
const systemSeries = computed(() => [
  { name: 'RAM %', color: '#38bdf8', points: points.value.map((p) => ({ x: p.epoch, y: p.memory_used_percent })) },
  { name: 'Disk %', color: '#eab308', points: points.value.map((p) => ({ x: p.epoch, y: p.disk_used_percent })) },
  { name: 'Load 1m', color: '#f43f5e', points: points.value.map((p) => ({ x: p.epoch, y: p.load_1m })) },
])

function def(key: string) {
  return metricDefs.value[key]?.description ?? ''
}
</script>
