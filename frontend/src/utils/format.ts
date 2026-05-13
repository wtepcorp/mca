export function fmt(value: unknown, digits = 0): string {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—'
  return Number(value).toLocaleString('ru-RU', { maximumFractionDigits: digits })
}

export function ageText(iso?: string): string {
  if (!iso) return 'нет данных'
  const age = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000)
  if (age < 60) return `${Math.round(age)} сек назад`
  if (age < 3600) return `${Math.round(age / 60)} мин назад`
  return `${Math.round(age / 3600)} ч назад`
}

export function shortId(id = ''): string {
  return id.replace('minecraft:', 'mc:')
}
