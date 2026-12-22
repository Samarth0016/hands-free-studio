/** Every time on the page is shown in the timezone the API names. */
export function makeClock(timezone: string, now: number) {
  const time = new Intl.DateTimeFormat('en-US', { timeZone: timezone, hour: 'numeric', minute: '2-digit' })
  const day = new Intl.DateTimeFormat('en-CA', { timeZone: timezone }) // YYYY-MM-DD
  const long = new Intl.DateTimeFormat('en-GB', { timeZone: timezone, weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })
  const today = day.format(now)

  const clock = {
    today,
    longDate: () => long.format(now).replace(',', ''),
    // The space is made non-breaking so "9:00" and "AM" stay together.
    time: (iso: string) => time.format(new Date(iso)).replace(/\s/, '\u00a0'),
    /** "9:00 AM today", "9:00 AM tomorrow", "9:00 AM on 24 Dec" */
    when: (iso: string) => {
      const name = clock.dayOf(iso)
      return `${clock.time(iso)} ${/^\d/.test(name) ? 'on ' : ''}${name}`
    },
    dayOf: (iso: string) => clock.dayName(day.format(new Date(iso))),
    /** Takes YYYY-MM-DD. */
    dayName: (date: string) => {
      const distance = Math.round((Date.parse(date) - Date.parse(today)) / 86_400_000)
      if (distance === 0) return 'today'
      if (distance === 1) return 'tomorrow'
      if (distance === -1) return 'yesterday'
      return new Date(date).toLocaleDateString('en-GB', { timeZone: 'UTC', day: 'numeric', month: 'short' })
    },
    /** Short on purpose: it sits beside a live status. */
    since: (iso: string) => {
      const minutes = Math.floor((now - Date.parse(iso)) / 60_000)
      if (minutes < 1) return 'under a minute'
      if (minutes < 60) return `${minutes} min`
      return `${Math.floor(minutes / 60)} h ${minutes % 60} min`
    },
  }
  return clock
}

export type Clock = ReturnType<typeof makeClock>

/** "09:00" -> "9:00 AM" */
export function clockTime(hhmm: string): string {
  const [hours, minutes] = hhmm.split(':').map(Number)
  return `${hours % 12 || 12}:${String(minutes).padStart(2, '0')} ${hours < 12 ? 'AM' : 'PM'}`.replace(' ', '\u00a0')
}

export const count = (value: number) => value.toLocaleString('en-IN')

/** Views and likes, short enough to sit three in a row: 9,870 then 15.3K. */
export const tally = (value: number) =>
  value < 10_000 ? count(value) : value.toLocaleString('en-US', { notation: 'compact', maximumFractionDigits: 1 })

export function duration(seconds: number): string {
  const whole = Math.round(seconds)
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, '0')}`
}

export const capitalise = (text: string) => text.charAt(0).toUpperCase() + text.slice(1)

/** "uploaded_private" -> "Uploaded private", "PART 2/2 FINALE" -> "Part 2/2 finale" */
export const sentence = (text: string) => capitalise(text.replaceAll('_', ' ').toLowerCase())

/** Ends a sentence that came from the backend, whether or not it had a full stop. */
export const stop = (text: string) => (/[.!?।]$/.test(text.trim()) ? text.trim() : `${text.trim()}.`)

/** Tells screen readers and line breaking when text is Hindi: <p {...hindi(title)}> */
export const hindi = (text: string) => (/[\u0900-\u097F]/.test(text) ? { lang: 'hi' } : {})
