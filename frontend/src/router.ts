import { createRouter, createWebHashHistory } from 'vue-router'

const OverviewView = () => import('@/views/OverviewView.vue')
const HeatmapView = () => import('@/views/HeatmapView.vue')
const PlayersView = () => import('@/views/PlayersView.vue')
const PerformanceView = () => import('@/views/PerformanceView.vue')
const WorldView = () => import('@/views/WorldView.vue')
const AdminView = () => import('@/views/AdminView.vue')

export const routes = [
  { path: '/', name: 'overview', component: OverviewView, meta: { title: 'Обзор', subtitle: 'Ключевые метрики сервера' } },
  { path: '/heatmap', name: 'heatmap', component: HeatmapView, meta: { title: 'Тепловая карта', subtitle: 'Нагрузка по чанкам и игроки' } },
  { path: '/players', name: 'players', component: PlayersView, meta: { title: 'Игроки', subtitle: 'Онлайн, координаты и статистика' } },
  { path: '/performance', name: 'performance', component: PerformanceView, meta: { title: 'Производительность', subtitle: 'TPS, MSPT, Web RPS и система' } },
  { path: '/world', name: 'world', component: WorldView, meta: { title: 'Мир', subtitle: 'Entities, block entities и измерения' } },
  { path: '/admin', name: 'admin', component: AdminView, meta: { title: 'Админ-инфо', subtitle: 'Read-only состояние сервиса' } },
]

export default createRouter({
  history: createWebHashHistory(),
  routes,
})
