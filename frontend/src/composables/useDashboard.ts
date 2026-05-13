import { computed, onBeforeUnmount, onMounted, reactive } from 'vue'
import { fetchHistory, fetchSummary } from '@/api/client'
import type { DashboardSummary, HistoryResponse } from '@/types'

const state = reactive({
  summary: null as DashboardSummary | null,
  history: null as HistoryResponse | null,
  loading: false,
  error: '',
  timer: 0,
})

export function useDashboard() {
  async function refresh() {
    state.loading = true
    try {
      const [summary, history] = await Promise.all([fetchSummary(), fetchHistory(1440)])
      state.summary = summary
      state.history = history
      state.error = ''
    } catch (error) {
      state.error = error instanceof Error ? error.message : String(error)
    } finally {
      state.loading = false
    }
  }

  onMounted(() => {
    if (!state.summary) refresh()
    state.timer = window.setInterval(refresh, 15_000)
  })

  onBeforeUnmount(() => {
    if (state.timer) window.clearInterval(state.timer)
  })

  return {
    state,
    refresh,
    metricDefs: computed(() => state.summary?.metric_definitions ?? {}),
  }
}
