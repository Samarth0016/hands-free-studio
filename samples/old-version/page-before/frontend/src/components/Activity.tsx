import type { Clock } from '../format'
import type { CrewMember, LogEvent } from '../types'
import { Icon } from './Icon'
import './Activity.css'


export function Activity({ events, crew, clock }: { events: LogEvent[]; crew: CrewMember[]; clock: Clock }) {
  const name = (id: string) => crew.find((member) => member.id === id)?.name ?? id
  return (
    <section className="activity" aria-labelledby="activity-title">
      <h2 id="activity-title">Activity</h2>
      {events.length === 0 ? (
        <p className="empty">Nothing yet. Each step the crew takes is listed here, newest first.</p>
      ) : (
        <ol className="scroller" tabIndex={0} aria-labelledby="activity-title">
          {events.map((event) => (
            <li key={event.id} data-tone={event.agent} data-level={event.level}>
              <time dateTime={event.ts}>
                {clock.time(event.ts)}
                {clock.dayOf(event.ts) !== 'today' && <span>{clock.dayOf(event.ts)}</span>}
              </time>
              <p>
                {event.level !== 'info' && (
                  <>
                    <Icon name="alert" />
                    <span className="visually-hidden">{event.level === 'warn' ? 'Warning, ' : 'Error, '}</span>
                  </>
                )}
                <strong>{name(event.agent)}</strong> {event.message}
              </p>
            </li>
          ))}
        </ol>
      )}
    </section>
  )
}
