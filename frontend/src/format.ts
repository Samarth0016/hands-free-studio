/** Every time on the page is shown in the timezone the API names. */
export function makeClock(timezone: string, now: number) {
  const time = new Intl.DateTimeFormat('en-US', { timeZone: timezone, hour: 'numeric', minute: '2-digit' })
  const day = new Intl.DateTimeFormat('en-CA', { timeZone: timezone }) // YYYY-MM-DD
  const today = Date.parse(day.format(now))

  const clock = {
    /** "9:00 AM", with a space that keeps the two together. */
    time: (iso: string) => time.format(new Date(iso)).replace(/\s/, '\u00a0'),
    /** "today", "yesterday", "24 Dec" */
    day: (iso: string) => {
      const date = Date.parse(day.format(new Date(iso)))
      const distance = Math.round((date - today) / 86_400_000)
      if (distance === 0) return 'today'
      if (distance === 1) return 'tomorrow'
      if (distance === -1) return 'yesterday'
      return new Date(date).toLocaleDateString('en-GB', { timeZone: 'UTC', day: 'numeric', month: 'short' })
    },
    /** "today at 9:00 AM", "on 24 Dec at 9:00 AM" */
    when: (iso: string) => {
      const name = clock.day(iso)
      return `${/^\d/.test(name) ? 'on ' : ''}${name} at\u00a0${clock.time(iso)}`
    },
    /** How long ago, in hours. */
    hoursSince: (iso: string) => (now - Date.parse(iso)) / 3_600_000,
    /** YYYY-MM-DD in the app's timezone. */
    todayDate: () => day.format(now),
    /** YYYY-MM-DD for an ISO timestamp in the app's timezone. */
    dateOf: (iso: string) => day.format(new Date(iso)),
    /** HH:MM (24h) for time inputs in the app's timezone. */
    hhmm: (iso: string) => new Intl.DateTimeFormat('en-GB', { timeZone: timezone, hour: '2-digit', minute: '2-digit', hour12: false }).format(new Date(iso)),
  }
  return clock
}

export type Clock = ReturnType<typeof makeClock>

export const count = (value: number) => value.toLocaleString('en-IN')

/** 9,870 and then 15.3K. */
export const tally = (value: number) =>
  value < 10_000 ? count(value) : value.toLocaleString('en-US', { notation: 'compact', maximumFractionDigits: 1 })

export const plural = (value: number, one: string, many = `${one}s`) => `${tally(value)} ${value === 1 ? one : many}`

export const capitalise = (text: string) => text.charAt(0).toUpperCase() + text.slice(1)

/** Ends a sentence that came from the backend, whether or not it had a full stop. */
export const stop = (text: string) => (/[.!?।]$/.test(text.trim()) ? text.trim() : `${text.trim()}.`)

/** Tells screen readers and line breaking when text is Hindi: <p {...hindi(title)}> */
export const hindi = (text: string) => (/[\u0900-\u097F]/.test(text) ? { lang: 'hi' } : {})
