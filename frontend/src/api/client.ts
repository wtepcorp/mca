import type { DashboardSummary, HistoryResponse } from '@/types'

async function getJson<T>(url: string): Promise<T> {
  const response = await fetch(url, { cache: 'no-store' })
  if (!response.ok) throw new Error(`HTTP ${response.status}: ${url}`)
  return response.json() as Promise<T>
}

export function fetchSummary(): Promise<DashboardSummary> {
  return getJson<DashboardSummary>('/api/summary')
}

export function fetchMap(): Promise<DashboardSummary> {
  return getJson<DashboardSummary>('/api/map')
}

export function fetchHistory(limit = 1440): Promise<HistoryResponse> {
  return getJson<HistoryResponse>(`/api/history?limit=${limit}`)
}
