// Calendar dates as the person sees them, written "2026-12-22". They have no time and no time zone,
// so all arithmetic is in UTC, where every day has 24 hours.

const DAY_MS = 24 * 60 * 60 * 1000

/** Today where the browser is. */
export function today(now = new Date()): string {
  const local = new Date(Date.UTC(now.getFullYear(), now.getMonth(), now.getDate()))
  return local.toISOString().slice(0, 10)
}

/** Whether it is a date the log can have. */
export function isDay(text: string): boolean {
  if (!/^2[01]\d\d-\d\d-\d\d$/.test(text)) return false
  const date = new Date(`${text}T00:00:00Z`)
  return !Number.isNaN(date.getTime()) && date.toISOString().startsWith(text) && text < '2101'
}

export function addDays(day: string, count: number): string {
  return new Date(Date.parse(`${day}T00:00:00Z`) + count * DAY_MS).toISOString().slice(0, 10)
}

/** The Monday of the day's week. */
export function mondayOf(day: string): string {
  return addDays(day, -((new Date(`${day}T00:00:00Z`).getUTCDay() + 6) % 7))
}

const LONG = new Intl.DateTimeFormat('en-GB', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' })
const SHORT = new Intl.DateTimeFormat('en-GB', { weekday: 'short', day: 'numeric', month: 'short', timeZone: 'UTC' })
const YEAR = new Intl.DateTimeFormat('en-GB', { dateStyle: 'full', timeZone: 'UTC' })

/** "Today", "Yesterday", or null for any other day. */
export function nearName(day: string): string | null {
  if (day === today()) return 'Today'
  if (day === addDays(today(), -1)) return 'Yesterday'
  if (day === addDays(today(), 1)) return 'Tomorrow'
  return null
}

/** "Tuesday 22 December", with the year when it isn't this one. */
export function writeDay(day: string): string {
  return (day.slice(0, 4) === today().slice(0, 4) ? LONG : YEAR).format(Date.parse(day))
}

const RANGE = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'long', timeZone: 'UTC' })
const RANGE_YEAR = new Intl.DateTimeFormat('en-GB', { dateStyle: 'long', timeZone: 'UTC' })

/** "21–27 December", with the year when it isn't all in this one. */
export function writeWeek(monday: string): string {
  const sunday = addDays(monday, 6)
  const year = today().slice(0, 4)
  const format = monday.startsWith(year) && sunday.startsWith(year) ? RANGE : RANGE_YEAR
  return format.formatRange(Date.parse(monday), Date.parse(sunday))
}

/** "Tue 22 Dec" */
export const writeShortDay = (day: string) => SHORT.format(Date.parse(day))

const MONTH = new Intl.DateTimeFormat('en-GB', { month: 'long', year: 'numeric', timeZone: 'UTC' })

/** "December 2026" */
export const writeMonth = (day: string) => MONTH.format(Date.parse(day))

const WEEKDAY = new Intl.DateTimeFormat('en-GB', { weekday: 'short', timeZone: 'UTC' })

/** "Tue" */
export const writeWeekday = (day: string) => WEEKDAY.format(Date.parse(day))
