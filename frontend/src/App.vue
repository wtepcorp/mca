<template>
  <div class="app-dark shell">
    <aside class="sidebar">
      <div class="brand">
        <div class="brand-mark">M</div>
        <div><strong>MCA Monitor</strong><span>v{{ summary?.app?.version ?? '—' }}</span></div>
      </div>
      <nav class="nav">
        <RouterLink v-for="item in nav" :key="item.to" :to="item.to" class="nav-item">
          <i :class="item.icon" /> <span>{{ item.label }}</span>
        </RouterLink>
      </nav>
      <div class="sidebar-footer">
        <Tag :severity="summary?.live?.online ? 'success' : 'danger'" :value="summary?.live?.online ? 'RCON online' : 'RCON offline'" />
        <span class="muted">Scan: {{ scanAge }}</span>
      </div>
    </aside>

    <main class="main">
      <header class="topbar">
        <div><div class="eyebrow">{{ route.meta.subtitle }}</div><h1>{{ route.meta.title }}</h1></div>
        <div class="top-actions">
          <span class="muted">{{ state.error || servedAt }}</span>
          <Button label="Обновить" icon="pi pi-refresh" :loading="state.loading" @click="refresh" />
        </div>
      </header>
      <RouterView />
    </main>
  </div>
</template>

<script setup lang="ts">
import { computed, provide } from 'vue'
import { useRoute } from 'vue-router'
import { useDashboard } from '@/composables/useDashboard'
import { ageText } from '@/utils/format'

const route = useRoute()
const { state, refresh, metricDefs } = useDashboard()
provide('dashboardState', state)
provide('metricDefs', metricDefs)
provide('refreshDashboard', refresh)

const summary = computed(() => state.summary)
const scanAge = computed(() => ageText(summary.value?.scan?.finished_at ?? summary.value?.generated_at))
const servedAt = computed(() => summary.value?.served_at ? `обновлено ${ageText(summary.value.served_at)}` : 'ожидание данных')
const nav = [
  { to: '/', label: 'Обзор', icon: 'pi pi-home' },
  { to: '/heatmap', label: 'Тепловая карта', icon: 'pi pi-map' },
  { to: '/players', label: 'Игроки', icon: 'pi pi-users' },
  { to: '/performance', label: 'Производительность', icon: 'pi pi-chart-line' },
  { to: '/world', label: 'Мир', icon: 'pi pi-globe' },
  { to: '/admin', label: 'Админ-инфо', icon: 'pi pi-server' },
]
</script>
