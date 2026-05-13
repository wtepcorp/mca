<template>
  <section class="view grid">
    <div class="grid cards-grid">
      <MetricCard title="Dimensions" :value="fmt(totals.dimensions)" unit="шт" description="Количество измерений, найденных по папкам мира." tone="accent" />
      <MetricCard title="Chunks" :value="fmt(totals.chunks)" unit="шт" description="Просканированные chunks из region/entities файлов." />
      <MetricCard title="Entities" :value="fmt(totals.entities)" unit="шт" :description="def('entities')" />
      <MetricCard title="Block entities" :value="fmt(totals.block_entities)" unit="шт" :description="def('block_entities')" />
      <MetricCard title="Dropped items" :value="fmt(totals.items)" unit="шт" :description="def('items')" />
      <MetricCard title="Create BE" :value="fmt(totals.create_block_entities)" unit="шт" :description="def('create_block_entities')" />
    </div>

    <div class="grid three-col">
      <div class="panel scroll-panel">
        <div class="panel-head"><h2>Измерения</h2><span class="muted">summary без массива chunks</span></div>
        <div class="list">
          <button v-for="dimension in dimensions" :key="dimension.id" class="list-item button-item" :class="{ active: dimension.id === dimensionId }" @click="dimensionId = dimension.id">
            <span class="row"><strong>{{ dimension.name }}</strong><span>{{ fmt(dimension.totals?.score, 0) }}</span></span>
            <small>{{ fmt(dimension.totals?.chunks) }} chunks · {{ fmt(dimension.totals?.entities) }} entities · {{ fmt(dimension.totals?.block_entities) }} block entities</small>
          </button>
        </div>
      </div>

      <div class="panel scroll-panel">
        <div class="panel-head"><h2>Top entities</h2><span class="muted">{{ selectedDimension?.name || '—' }}</span></div>
        <div class="chips">
          <span v-for="item in topEntries(selectedDimension?.top_entities)" :key="item.key" class="chip">{{ shortId(item.key) }}: {{ item.value }}</span>
          <span v-if="!topEntries(selectedDimension?.top_entities).length" class="muted">Нет данных.</span>
        </div>
        <Divider />
        <div class="chips">
          <span v-for="item in topEntries(selectedDimension?.top_items)" :key="`item:${item.key}`" class="chip">{{ shortId(item.key) }}: {{ item.value }}</span>
        </div>
      </div>

      <div class="panel scroll-panel">
        <div class="panel-head"><h2>Top block entities</h2><span class="muted">risk candidates</span></div>
        <div class="chips">
          <span v-for="item in topEntries(selectedDimension?.top_block_entities)" :key="item.key" class="chip">{{ shortId(item.key) }}: {{ item.value }}</span>
        </div>
      </div>
    </div>

    <div class="grid two-col">
      <div class="panel">
        <div class="panel-head"><h2>Load score history</h2><span class="muted">world scan</span></div>
        <LineChart :series="worldSeries" :min="0" />
      </div>
      <div class="panel">
        <div class="panel-head"><h2>Level и log</h2><span class="muted">read-only</span></div>
        <InfoList :items="levelItems" />
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, inject, ref, watch, type ComputedRef } from 'vue'
import InfoList from '@/components/InfoList.vue'
import LineChart from '@/components/LineChart.vue'
import MetricCard from '@/components/MetricCard.vue'
import type { DashboardSummary, HistoryResponse, MetricDefinition } from '@/types'
import { ageText, fmt, shortId } from '@/utils/format'

const state = inject('dashboardState') as { summary: DashboardSummary | null; history: HistoryResponse | null }
const metricDefs = inject('metricDefs') as ComputedRef<Record<string, MetricDefinition>>
const dimensionId = ref('')
const summary = computed(() => state.summary)
const totals = computed(() => summary.value?.world?.totals ?? {})
const dimensions = computed(() => summary.value?.dimensions ?? [])
const selectedDimension = computed(() => dimensions.value.find((item) => item.id === dimensionId.value) ?? dimensions.value[0] ?? null)
const worldSeries = computed(() => [
  { name: 'score', color: '#f97316', points: (state.history?.points ?? []).map((p) => ({ x: p.epoch, y: p.score })) },
  { name: 'entities', color: '#38bdf8', points: (state.history?.points ?? []).map((p) => ({ x: p.epoch, y: p.entities })) },
  { name: 'block entities', color: '#a78bfa', points: (state.history?.points ?? []).map((p) => ({ x: p.epoch, y: p.block_entities })) },
])
const levelItems = computed(() => {
  const level = summary.value?.world?.level ?? {}
  const log = summary.value?.world?.log ?? {}
  return [
    { label: 'Мир', value: String(level.level_name ?? '—'), description: summary.value?.world?.path ?? '' },
    { label: 'Spawn', value: `${level.spawn?.x ?? '—'} / ${level.spawn?.y ?? '—'} / ${level.spawn?.z ?? '—'}`, description: `DataVersion ${level.data_version ?? '—'}` },
    { label: 'Погода', value: level.thundering ? 'гроза' : level.raining ? 'дождь' : 'ясно' },
    { label: 'Can\'t keep up tail', value: fmt(log.cant_keep_up_count_tail), description: `max ${fmt(log.max_ms_behind_tail)} ms behind в хвосте latest.log` },
    { label: 'Последний scan', value: ageText(summary.value?.scan?.finished_at), description: `${fmt(summary.value?.scan?.files_scanned)} файлов прочитано, ${fmt(summary.value?.scan?.files_cached)} из cache` },
  ]
})

function topEntries(source?: Record<string, number>) {
  return Object.entries(source ?? {}).slice(0, 24).map(([key, value]) => ({ key, value }))
}

function def(key: string) {
  return metricDefs.value[key]?.description ?? ''
}

watch(dimensions, (items) => {
  if (!dimensionId.value && items.length) dimensionId.value = items[0].id
}, { immediate: true })
</script>
