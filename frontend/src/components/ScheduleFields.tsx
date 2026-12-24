import type { ScheduleInput, Visibility } from '../types'

interface Props {
  value: ScheduleInput
  onChange: (next: ScheduleInput) => void
  minDate?: string
  idPrefix: string
}

/** Shared date, time-window (e.g. 11:00 to 11:30), and visibility inputs for app-side scheduled posts. */
export function ScheduleFields({ value, onChange, minDate, idPrefix }: Props) {
  return (
    <div className="sched-fields">
      <label className="sched-field" htmlFor={`${idPrefix}-date`}>
        <span>Date</span>
        <input
          id={`${idPrefix}-date`}
          type="date"
          value={value.date ?? ''}
          min={minDate}
          onChange={(e) => onChange({ ...value, date: e.target.value })}
        />
      </label>
      <label className="sched-field" htmlFor={`${idPrefix}-start`}>
        <span>From</span>
        <input
          id={`${idPrefix}-start`}
          type="time"
          value={value.start_time}
          required
          onChange={(e) => onChange({ ...value, start_time: e.target.value })}
        />
      </label>
      <label className="sched-field" htmlFor={`${idPrefix}-end`}>
        <span>To</span>
        <input
          id={`${idPrefix}-end`}
          type="time"
          value={value.end_time}
          required
          onChange={(e) => onChange({ ...value, end_time: e.target.value })}
        />
      </label>
      <label className="sched-field" htmlFor={`${idPrefix}-vis`}>
        <span>Post as</span>
        <select
          id={`${idPrefix}-vis`}
          value={value.visibility}
          onChange={(e) => onChange({ ...value, visibility: e.target.value as Visibility })}
        >
          <option value="public">Public</option>
          <option value="unlisted">Unlisted</option>
          <option value="private">Private</option>
        </select>
      </label>
    </div>
  )
}
