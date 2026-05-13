<template>
  <section class="view grid">
    <div class="grid cards-grid">
      <MetricCard title="Версия" :value="summary?.app?.version ?? '—'" unit="MCA Monitor" description="Версия backend/frontend пакета." tone="accent" />
      <MetricCard title="Health" :value="summary?.served_at ? 'ok' : 'нет данных'" unit="API" description="Если summary обновляется, HTTP API отвечает." :tone="summary?.served_at ? 'good' : 'bad'" />
      <MetricCard title="Requests 5m" :value="fmt(requests.requests_5m)" unit="req" description="Количество web-запросов к панели за 5 минут." />
      <MetricCard title="History" :value="fmt(summary?.history?.points)" unit="точек" description="Локальная история в data/history.json." />
      <MetricCard title="Disk" :value="fmt(summary?.system?.disk?.used_percent, 1)" unit="%" :description="def('disk_used')" />
      <MetricCard title="Scan errors" :value="fmt(errors.length)" unit="шт" description="Ошибки последнего read-only scan мира." :tone="errors.length ? 'warn' : 'good'" />
    </div>

    <div class="grid two-col">
      <div class="panel">
        <div class="panel-head"><h2>Service</h2><span class="muted">без секретов</span></div>
        <InfoList :items="serviceItems" />
      </div>
      <div class="panel">
        <div class="panel-head"><h2>API</h2><span class="muted">read-only endpoints</span></div>
        <div class="list">
          <a v-for="endpoint in endpoints" :key="endpoint.path" :href="endpoint.path" target="_blank" class="list-item text-link">
            <strong>{{ endpoint.path }}</strong><small>{{ endpoint.description }}</small>
          </a>
        </div>
      </div>
      <div class="panel">
        <div class="panel-head"><h2>Ошибки scan</h2><span class="muted">последние 100 максимум</span></div>
        <pre class="code-block">{{ errors.length ? errors.join('\n') : 'Ошибок последнего scan нет.' }}</pre>
      </div>
      <div class="panel">
        <div class="panel-head"><h2>Обновление</h2><span class="muted">systemd safe flow</span></div>
        <pre class="code-block">admin_dashboard/update.sh
sudo systemctl restart mc-admin-dashboard.service
curl http://127.0.0.1:8765/api/health</pre>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, inject, type ComputedRef } from 'vue'
import InfoList from '@/components/InfoList.vue'
import MetricCard from '@/components/MetricCard.vue'
import type { DashboardSummary, HistoryResponse, MetricDefinition } from '@/types'
import { ageText, fmt } from '@/utils/format'

const state = inject('dashboardState') as { summary: DashboardSummary | null; history: HistoryResponse | null }
const metricDefs = inject('metricDefs') as ComputedRef<Record<string, MetricDefinition>>
const summary = computed(() => state.summary)
const requests = computed(() => (summary.value?.service?.requests ?? {}) as Record<string, any>)
const errors = computed(() => (summary.value?.scan?.errors ?? []) as string[])
const serviceItems = computed(() => [
  { label: 'App', value: `${summary.value?.app?.name ?? '—'} ${summary.value?.app?.version ?? ''}`, description: 'Статические файлы отдаются Python backend.' },
  { label: 'Served at', value: ageText(summary.value?.served_at), description: summary.value?.served_at ?? '' },
  { label: 'Generated at', value: ageText(summary.value?.generated_at), description: 'Время последнего snapshot scan.' },
  { label: 'History retention', value: `${fmt(summary.value?.history?.retention_days)} дней`, description: `Интервал ${fmt(summary.value?.history?.interval_seconds)} s, лимит ${fmt(summary.value?.history?.max_points)} точек.` },
  { label: 'Java process', value: summary.value?.system?.minecraft_process?.pid ? `pid ${summary.value.system.minecraft_process.pid}` : 'не найден', description: `RSS ${fmt(summary.value?.system?.minecraft_process?.rss_gb, 2)} GB, threads ${fmt(summary.value?.system?.minecraft_process?.threads)}` },
])
const endpoints = [
  { path: '/api/health', description: 'Минимальная проверка, версия и время.' },
  { path: '/api/summary', description: 'Легкий summary без полного массива chunks.' },
  { path: '/api/map', description: 'Тяжелая heatmap с chunks, грузится только на странице карты.' },
  { path: '/api/history?limit=1440', description: 'История метрик для графиков.' },
]

function def(key: string) {
  return metricDefs.value[key]?.description ?? ''
}
</script>
