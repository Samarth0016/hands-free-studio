import { hindi, type Clock } from '../format'
import type { PromptItem } from '../types'

interface Props {
  item: PromptItem
  clock: Clock
  onRestore: (version: number, prompt: string) => void
}

export function VersionHistory({ item, clock, onRestore }: Props) {
  const earlier = item.history.filter((entry) => entry.version !== item.version)
  if (!earlier.length) return null
  return (
    <details className="history">
      <summary>Earlier versions</summary>
      <ol>
        {earlier.map((entry) => {
          const difference = firstDifference(entry.prompt, item.prompt)
          return (
            <li key={entry.version}>
              <div>
                <strong>Version {entry.version}, {clock.when(entry.created_at)}</strong>
                <p {...hindi(difference)}>{difference || 'The same text as now.'}</p>
              </div>
              <button type="button" onClick={() => onRestore(entry.version, entry.prompt)}>
                Restore<span className="visually-hidden"> version {entry.version}</span>
              </button>
            </li>
          )
        })}
      </ol>
    </details>
  )
}

/** The first line this version has and the current one doesn't: the quickest way to tell versions apart. */
function firstDifference(old: string, current: string): string {
  const now = new Set(current.split('\n').map((line) => line.trim()))
  const line = old.split('\n').find((candidate) => candidate.trim() && !now.has(candidate.trim()))
  if (line) return line.trim().replace(/^[-*•]\s+/, '')
  return old.trim() === current.trim() ? '' : 'Shorter: every line is also in the current version.'
}
