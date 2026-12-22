import { capitalise, hindi, type Clock } from '../format'
import type { PromptItem } from '../types'

interface Props {
  item: PromptItem
  clock: Clock
  onRestore: (version: number, prompt: string) => void
}

export function VersionHistory({ item, clock, onRestore }: Props) {
  const earlier = item.history.filter((entry) => entry.version !== item.version)
  return (
    <section className="history" aria-labelledby="history-title">
      <h3 id="history-title">Earlier versions</h3>
      {earlier.length === 0 ? (
        <p>None yet. Each save keeps the version before it here.</p>
      ) : (
        <ol className="scroller" tabIndex={0} aria-labelledby="history-title">
          {earlier.map((entry) => {
            const difference = firstDifference(entry.prompt, item.prompt)
            return (
              <li key={entry.version}>
                <div>
                  <strong>Version {entry.version}</strong>
                  <span>{capitalise(clock.when(entry.created_at))}</span>
                </div>
                <button type="button" onClick={() => onRestore(entry.version, entry.prompt)}>
                  Restore<span className="visually-hidden"> version {entry.version}</span>
                </button>
                <p {...hindi(difference)}>{difference || 'Same text as the current version.'}</p>
              </li>
            )
          })}
        </ol>
      )}
    </section>
  )
}

/** The first line this version has and the current one doesn't: the quickest way to tell versions apart. */
function firstDifference(old: string, current: string): string {
  const now = new Set(current.split('\n').map((line) => line.trim()))
  const line = old.split('\n').find((candidate) => candidate.trim() && !now.has(candidate.trim()))
  if (line) return line.trim().replace(/^[-*•]\s+/, '')
  return old.trim() === current.trim() ? '' : 'Shorter: every line is also in the current version.'
}
