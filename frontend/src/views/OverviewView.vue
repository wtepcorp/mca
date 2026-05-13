<template>
  <section class="view grid">
    <div class="grid cards-grid">
      <MetricCard title="TPS" :value="fmt(tpsMin, 2)" unit="ticks/s" :description="def('tps')" :tone="tpsTone" />
      <MetricCard title="MSPT" :value="fmt(mspt, 1)" unit="ms/tick" :description="def('mspt')" :tone="msptTone" />
      <MetricCard title="Игроки" :value="`${online}/${maxPlayers}`" unit="онлайн" :description="def('online')" tone="accent" />
      <MetricCard title="Load score" :value="fmt(totals.score, 0)" unit="score" :description="def('score')" />
      <MetricCard title="Сущности" :value="fmt(totals.entities)" unit="шт" :description="def('entities')" />
      <MetricCard title="Block entities" :value="fmt(totals.block_entities)" unit="шт" :description="def('block_entities')" />
    </div>

    <div class="grid three-col">
      <div class="panel">
        <div class="panel-head"><h2>Стабильность сервера</h2><span class="muted">История за последние точки</span></div>
        <LineChart :series="healthSeries" :min="0" :max="20" />
      </div>

      <div class="panel">
        <div class="panel-head"><h2>Самые горячие chunks</h2><RouterLink to="/heatmap" class="text-link">карта</RouterLink></div>
        <div class="list scroll-panel">
          <div v-for="chunk in hottest" :key="`${chunk.dimension}:${chunk.x}:${chunk.z}`" class="list-item">
            <div class="row"><strong>{{ chunk.dimension_name || chunk.dimension }}</strong><span>{{ fmt(chunk.score, 1) }}</span></div>
            <small>Chunk {{ chunk.x }}, {{ chunk.z }} · X {{ chunk.block_min_x }}..{{ chunk.block_min_x + 15 }} · Z {{ chunk.block_min_z }}..{{ chunk.block_min_z + 15 }}</small>
          </div>
          <div v-if="!hottest.length" class="muted panel-pad">Нет данных scan.</div>
        </div>
      </div>

      <div class="panel">
        <div class="panel-head"><h2>Состояние</h2><span class="muted">read-only</span></div>
        <InfoList :items="statusItems" />
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, inject, type ComputedRef } from 'vue'
import InfoList from '@/components/InfoList.vue'
import LineChart from '@/components/LineChart.vue'
import MetricCard from '@/components/MetricCard.vue'
import type { DashboardSummary, HistoryResponse, MetricDefinition } from '@/types'
import { ageText, fmt } from '@/utils/format'

const state = inject('dashboardState') as { summary: DashboardSummary | null; history: HistoryResponse | null }
const metricDefs = inject('metricDefs') as ComputedRef<Record<string, MetricDefinition>>

const summary = computed(() => state.summary)
const history = computed(() => state.history?.points ?? [])
const totals = computed(() => summary.value?.world?.totals ?? {})
const live = computed(() => summary.value?.live ?? {})
const players = computed(() => (live.value.players ?? {}) as Record<string, any>)
const tps = computed(() => (live.value.tps ?? {}) as Record<string, any>)
const tpsMin = computed(() => tps.value.available ? tps.value.min : null)
const mspt = computed(() => {
  const values = ((tps.value.per_dimension ?? []) as Array<Record<string, any>>).map((item) => item.mspt).filter((value) => value !== null && value !== undefined)
  return values.length ? values.reduce((sum, value) => sum + Number(value), 0) / values.length : history.value.at(-1)?.mspt ?? null
})
const online = computed(() => Number(players.value.online ?? 0))
const maxPlayers = computed(() => players.value.max ?? '—')
const hottest = computed(() => summary.value?.world?.hottest_chunks ?? [])

const tpsTone = computed(() => tpsMin.value === null ? '' : tpsMin.value >= 19 ? 'good' : tpsMin.value >= 16 ? 'warn' : 'bad')
const msptTone = computed(() => mspt.value === null ? '' : mspt.value <= 50 ? 'good' : mspt.value <= 75 ? 'warn' : 'bad')
const healthSeries = computed(() => [
  { name: 'TPS min', color: '#22c55e', points: history.value.map((p) => ({ x: p.epoch, y: p.tps_min })) },
  { name: 'TPS avg', color: '#38bdf8', points: history.value.map((p) => ({ x: p.epoch, y: p.tps_avg })) },
])
const statusItems = computed(() => [
  { label: 'RCON', value: live.value.online ? 'online' : 'offline', description: live.value.error || def('rcon_latency') },
  { label: 'Последний scan', value: ageText(summary.value?.scan?.finished_at ?? summary.value?.generated_at), description: `занял ${fmt(summary.value?.scan?.duration_seconds, 2)} s` },
  { label: 'Cache scan', value: `${fmt(summary.value?.scan?.files_cached)}/${fmt(summary.value?.scan?.files_total)}`, description: def('cache_hit_rate') },
  { label: 'Web RPS', value: fmt(summary.value?.service?.requests?.rps_60s, 2), description: def('web_rps') },
])

function def(key: string) {
  return metricDefs.value[key]?.description ?? ''
}
</script>
