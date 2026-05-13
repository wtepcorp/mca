export interface MetricDefinition {
  label: string
  unit: string
  description: string
}

export interface ChunkInfo {
  x: number
  z: number
  block_min_x: number
  block_min_z: number
  score: number
  entities: number
  block_entities: number
  items: number
  falling_blocks: number
  villagers: number
  corpses: number
  create_block_entities: number
  top_entities: Record<string, number>
  top_block_entities: Record<string, number>
  top_items: Record<string, number>
  dimension?: string
  dimension_name?: string
}

export interface DimensionInfo {
  id: string
  name: string
  bounds: { min_x: number | null; max_x: number | null; min_z: number | null; max_z: number | null }
  totals: Record<string, number>
  top_entities: Record<string, number>
  top_block_entities: Record<string, number>
  top_items: Record<string, number>
  hottest_chunks: ChunkInfo[]
  chunks?: ChunkInfo[]
}

export interface PlayerInfo {
  uuid: string
  name: string
  stats?: Record<string, number>
  saved?: Record<string, string | number | null>
  stats_mtime?: string
  playerdata_mtime?: string
  saved_error?: string
}

export interface HistoryPoint {
  epoch: number
  time: string
  tps_min: number | null
  tps_avg: number | null
  mspt: number | null
  rcon_latency_ms: number | null
  web_rps_60s: number | null
  online: number
  max_players: number | null
  score: number | null
  entities: number | null
  block_entities: number | null
  items?: number | null
  falling_blocks?: number | null
  create_block_entities?: number | null
  disk_used_percent: number | null
  memory_used_percent: number | null
  load_1m: number | null
  load_5m: number | null
  java_rss_gb: number | null
  rcon_online?: boolean
}

export interface DashboardSummary {
  app?: { name: string; version: string }
  served_at?: string
  generated_at?: string
  scan?: Record<string, any>
  world?: {
    path?: string
    level?: Record<string, any>
    totals?: Record<string, number>
    hottest_chunks?: ChunkInfo[]
    players?: PlayerInfo[]
    log?: Record<string, any>
  }
  dimensions?: DimensionInfo[]
  live?: Record<string, any>
  system?: Record<string, any>
  service?: Record<string, any>
  history?: Record<string, any>
  metric_definitions?: Record<string, MetricDefinition>
}

export interface HistoryResponse {
  points: HistoryPoint[]
  updated_at: string
  interval_seconds: number
  retention_days: number
  max_points: number
}
