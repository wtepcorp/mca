<template>
  <section class="view map-layout">
    <div class="panel map-panel">
      <div class="map-toolbar">
        <div class="control grow">
          <label>Измерение</label>
          <Select v-model="dimensionId" :options="dimensionOptions" option-label="label" option-value="value" fluid />
        </div>
        <div class="control grow">
          <label>Метрика</label>
          <Select v-model="metric" :options="metricOptions" option-label="label" option-value="value" fluid />
        </div>
        <Button label="Загрузить карту" icon="pi pi-map" :loading="loading" @click="loadMap" />
        <div class="legend"><span class="legend-chip low" /><span class="legend-chip mid" /><span class="legend-chip high" /><span class="legend-chip extreme" /> выше нагрузка</div>
      </div>

      <HeatmapCanvas :dimension="dimension" :metric="metric" :players="players" :live-positions="livePositions" @select="selectedChunk = $event" />

      <div class="map-footer">
        <span>{{ dimension?.totals?.chunks ? fmt(dimension.totals.chunks) : '—' }} chunks</span>
        <span>Score {{ fmt(dimension?.totals?.score, 0) }}</span>
        <span>Колесо: zoom · drag: перемещение · click: выбор</span>
      </div>
    </div>

    <aside class="map-side">
      <div class="panel scroll-panel">
        <div class="panel-head"><h2>Выбранный chunk</h2><span class="muted">{{ error || loadedAt }}</span></div>
        <InfoList :items="chunkItems" />
        <Divider />
        <div class="chips">
          <span v-for="item in topEntries(selectedChunk?.top_entities)" :key="item.key" class="chip">{{ shortId(item.key) }}: {{ item.value }}</span>
          <span v-for="item in topEntries(selectedChunk?.top_block_entities)" :key="`be:${item.key}`" class="chip">{{ shortId(item.key) }}: {{ item.value }}</span>
        </div>
      </div>

      <div class="panel scroll-panel">
        <div class="panel-head"><h2>Топ chunks</h2><span class="muted">по score</span></div>
        <div class="list">
          <button v-for="chunk in dimension?.hottest_chunks ?? []" :key="`${chunk.x}:${chunk.z}`" class="list-item button-item" @click="selectedChunk = chunk">
            <span class="row"><strong>Chunk {{ chunk.x }}, {{ chunk.z }}</strong><span>{{ fmt(chunk.score, 1) }}</span></span>
            <small>entities {{ fmt(chunk.entities) }} · BE {{ fmt(chunk.block_entities) }} · items {{ fmt(chunk.items) }}</small>
          </button>
          <div v-if="!(dimension?.hottest_chunks ?? []).length" class="muted">Нажми «Загрузить карту», чтобы получить chunks.</div>
        </div>
      </div>
    </aside>
  </section>
</template>

<script setup lang="ts">
import { computed, inject, onMounted, ref, watch } from 'vue'
import HeatmapCanvas from '@/components/HeatmapCanvas.vue'
import InfoList from '@/components/InfoList.vue'
import { fetchMap } from '@/api/client'
import type { ChunkInfo, DashboardSummary } from '@/types'
import { ageText, fmt, shortId } from '@/utils/format'

const shellState = inject('dashboardState') as { summary: DashboardSummary | null }
const mapSummary = ref<DashboardSummary | null>(null)
const loading = ref(false)
const error = ref('')
const dimensionId = ref('')
const metric = ref<keyof ChunkInfo>('score')
const selectedChunk = ref<ChunkInfo | null>(null)

const source = computed(() => mapSummary.value ?? shellState.summary)
const dimensions = computed(() => source.value?.dimensions ?? [])
const dimension = computed(() => dimensions.value.find((item) => item.id === dimensionId.value) ?? dimensions.value[0] ?? null)
const players = computed(() => source.value?.world?.players ?? [])
const livePositions = computed(() => ((shellState.summary?.live?.players?.positions ?? []) as Array<Record<string, any>>))
const loadedAt = computed(() => mapSummary.value?.served_at ? `карта обновлена ${ageText(mapSummary.value.served_at)}` : 'карта еще не загружена')
const dimensionOptions = computed(() => dimensions.value.map((item) => ({ label: `${item.name} · ${fmt(item.totals?.chunks)} chunks`, value: item.id })))
const metricOptions = [
  { label: 'Load score', value: 'score' },
  { label: 'Entities', value: 'entities' },
  { label: 'Block entities', value: 'block_entities' },
  { label: 'Dropped items', value: 'items' },
  { label: 'Falling blocks', value: 'falling_blocks' },
  { label: 'Create block entities', value: 'create_block_entities' },
  { label: 'Villagers', value: 'villagers' },
  { label: 'Corpses', value: 'corpses' },
]
const chunkItems = computed(() => {
  const chunk = selectedChunk.value
  if (!chunk) return [{ label: 'Chunk', value: 'не выбран', description: 'Наведи мышью на карту и нажми по нужному chunk.' }]
  return [
    { label: 'Chunk', value: `${chunk.x}, ${chunk.z}`, description: `blocks X ${chunk.block_min_x}..${chunk.block_min_x + 15}, Z ${chunk.block_min_z}..${chunk.block_min_z + 15}` },
    { label: 'Score', value: fmt(chunk.score, 2), description: 'Эвристическая нагрузка chunk.' },
    { label: 'Entities', value: fmt(chunk.entities), description: `${fmt(chunk.items)} dropped items, ${fmt(chunk.falling_blocks)} falling blocks` },
    { label: 'Block entities', value: fmt(chunk.block_entities), description: `${fmt(chunk.create_block_entities)} Create block entities` },
    { label: 'Villagers / corpses', value: `${fmt(chunk.villagers)} / ${fmt(chunk.corpses)}` },
  ]
})

async function loadMap() {
  loading.value = true
  try {
    mapSummary.value = await fetchMap()
    error.value = ''
  } catch (caught) {
    error.value = caught instanceof Error ? caught.message : String(caught)
  } finally {
    loading.value = false
  }
}

function topEntries(source?: Record<string, number>) {
  return Object.entries(source ?? {}).slice(0, 14).map(([key, value]) => ({ key, value }))
}

watch(dimensions, (items) => {
  if (!dimensionId.value && items.length) dimensionId.value = items[0].id
}, { immediate: true })
watch(dimensionId, () => { selectedChunk.value = null })
onMounted(loadMap)
</script>
