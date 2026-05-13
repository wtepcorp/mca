<template>
  <section class="view grid">
    <div class="grid cards-grid">
      <MetricCard title="Онлайн" :value="fmt(livePlayers.online)" :unit="`из ${livePlayers.max ?? '—'}`" :description="def('online')" tone="accent" />
      <MetricCard title="Известные игроки" :value="fmt(players.length)" unit="профилей" description="Профили из stats/playerdata мира." />
      <MetricCard title="Позиции RCON" :value="fmt(livePositions.length)" unit="игроков" description="Live-координаты берутся через read-only RCON команды data get." />
      <MetricCard title="RCON latency" :value="fmt(summary?.live?.latency_ms, 1)" unit="ms" :description="def('rcon_latency')" />
      <MetricCard title="Deaths" :value="fmt(totalDeaths)" unit="шт" description="Сумма по сохраненной статистике игроков." />
      <MetricCard title="Play time" :value="fmt(totalPlayHours, 1)" unit="часов" description="Суммарное игровое время из stats." />
    </div>

    <div class="grid two-col">
      <div class="panel scroll-panel">
        <div class="panel-head"><h2>Игроки</h2><span class="muted">{{ livePlayers.names?.join(', ') || 'никого онлайн' }}</span></div>
        <div class="players">
          <div v-for="player in mergedPlayers" :key="player.uuid" class="player">
            <div class="row"><strong><span class="online-dot" :class="{ on: player.online }" /> {{ player.name }}</strong><Tag :severity="player.online ? 'success' : 'secondary'" :value="player.online ? 'online' : 'offline'" /></div>
            <small>{{ posText(player) }}</small>
            <small>Игра: {{ fmt(player.stats?.play_hours, 1) }} ч · смерти {{ fmt(player.stats?.deaths) }} · mob kills {{ fmt(player.stats?.mob_kills) }}</small>
          </div>
          <div v-if="!mergedPlayers.length" class="muted">Нет playerdata/stats.</div>
        </div>
      </div>

      <div class="panel">
        <div class="panel-head"><h2>Статистика</h2><span class="muted">saved data</span></div>
        <LineChart :series="onlineSeries" :min="0" />
        <InfoList :items="infoItems" />
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, inject, type ComputedRef } from 'vue'
import InfoList from '@/components/InfoList.vue'
import LineChart from '@/components/LineChart.vue'
import MetricCard from '@/components/MetricCard.vue'
import type { DashboardSummary, HistoryResponse, MetricDefinition, PlayerInfo } from '@/types'
import { ageText, fmt } from '@/utils/format'

type PlayerRow = PlayerInfo & { online: boolean; live?: Record<string, any> }

const state = inject('dashboardState') as { summary: DashboardSummary | null; history: HistoryResponse | null }
const metricDefs = inject('metricDefs') as ComputedRef<Record<string, MetricDefinition>>
const summary = computed(() => state.summary)
const players = computed(() => summary.value?.world?.players ?? [])
const livePlayers = computed(() => (summary.value?.live?.players ?? { online: 0, max: null, names: [], positions: [] }) as Record<string, any>)
const livePositions = computed(() => (livePlayers.value.positions ?? []) as Array<Record<string, any>>)
const onlineNames = computed(() => new Set((livePlayers.value.names ?? []) as string[]))
const totalDeaths = computed(() => players.value.reduce((sum, player) => sum + Number(player.stats?.deaths ?? 0), 0))
const totalPlayHours = computed(() => players.value.reduce((sum, player) => sum + Number(player.stats?.play_hours ?? 0), 0))
const mergedPlayers = computed<PlayerRow[]>(() => players.value.map((player) => ({
  ...player,
  online: onlineNames.value.has(player.name),
  live: livePositions.value.find((item) => item.name === player.name),
})).sort((a, b) => Number(b.online) - Number(a.online) || a.name.localeCompare(b.name)))
const onlineSeries = computed(() => [{ name: 'online', color: '#22c55e', points: (state.history?.points ?? []).map((p) => ({ x: p.epoch, y: p.online })) }])
const infoItems = computed(() => [
  { label: 'RCON players raw', value: livePlayers.value.raw ? 'есть' : 'нет данных', description: livePlayers.value.raw || 'Команда list еще не вернула ответ.' },
  { label: 'Обновлено live', value: ageText(summary.value?.live?.updated_at), description: summary.value?.live?.error || 'Данные RCON.' },
  { label: 'Последний scan мира', value: ageText(summary.value?.scan?.finished_at), description: 'Playerdata читается во время scan мира.' },
])

function posText(player: PlayerRow) {
  const pos = player.live?.x !== undefined ? player.live : player.saved
  if (!pos || pos.x === null || pos.x === undefined) return 'координаты неизвестны'
  return `${pos.dimension ?? 'dimension?'} · X ${fmt(pos.x, 1)} · Y ${fmt(pos.y, 1)} · Z ${fmt(pos.z, 1)}`
}

function def(key: string) {
  return metricDefs.value[key]?.description ?? ''
}
</script>
