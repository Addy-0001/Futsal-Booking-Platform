const TIME = new Intl.DateTimeFormat('en-GB', {
  hour: '2-digit',
  minute: '2-digit',
  hour12: false,
})

const DAY = new Intl.DateTimeFormat('en-GB', {
  weekday: 'short',
  day: 'numeric',
  month: 'short',
})

export const time = (iso) => TIME.format(new Date(iso))
export const day = (iso) => DAY.format(new Date(iso))
export const range = (start, end) => `${time(start)} - ${time(end)}`

/** Local YYYY-MM-DD. `toISOString()` would shift the date across the UTC boundary. */
export function isoDate(d = new Date()) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(
    d.getDate(),
  ).padStart(2, '0')}`
}

export function addDays(iso, n) {
  const d = new Date(`${iso}T12:00:00`)
  d.setDate(d.getDate() + n)
  return isoDate(d)
}

export function relativeDay(iso) {
  const today = isoDate()
  if (iso === today) return 'Today'
  if (iso === addDays(today, 1)) return 'Tomorrow'
  if (iso === addDays(today, -1)) return 'Yesterday'
  return DAY.format(new Date(`${iso}T12:00:00`))
}

/** Nepali rupees. Bare "Rs." because NPR renders as "NPR" in most locales. */
export function money(value) {
  if (value === null || value === undefined || value === '') return '—'
  return `Rs. ${Number(value).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
}

export const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
