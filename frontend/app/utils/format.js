const TIME = new Intl.DateTimeFormat('en-GB', { hour: '2-digit', minute: '2-digit', hour12: false })
const DAY = new Intl.DateTimeFormat('en-GB', { weekday: 'short', day: 'numeric', month: 'short' })
const LONG = new Intl.DateTimeFormat('en-GB', {
  weekday: 'long',
  day: 'numeric',
  month: 'long',
})

export const time = (iso) => TIME.format(new Date(iso))
export const day = (iso) => DAY.format(new Date(iso))
export const range = (start, end) => `${time(start)} - ${time(end)}`

/** Local YYYY-MM-DD. toISOString() would shift across the UTC boundary. */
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

export function labelForDate(iso) {
  const today = isoDate()
  if (iso === today) return 'Today'
  if (iso === addDays(today, 1)) return 'Tomorrow'
  return LONG.format(new Date(`${iso}T12:00:00`))
}

/** The next `count` days as {iso, weekday, dayNum} for the date strip. */
export function upcomingDays(count = 7) {
  const out = []
  for (let i = 0; i < count; i++) {
    const iso = addDays(isoDate(), i)
    const d = new Date(`${iso}T12:00:00`)
    out.push({
      iso,
      weekday: d.toLocaleDateString('en-GB', { weekday: 'short' }),
      dayNum: d.getDate(),
    })
  }
  return out
}

/** Nepali rupees. Bare "Rs." because NPR renders as "NPR" in most locales. */
export function money(value) {
  if (value === null || value === undefined || value === '') return null
  return `Rs. ${Number(value).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
}
