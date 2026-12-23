import type { AppState } from '../types'
import './Header.css'

interface Props {
  channel: AppState['channel'] | null
  onPrompts: () => void
}

export function Header({ channel, onPrompts }: Props) {
  // SochaKabhi is written in two colours, like on the channel.
  const [, first, second] = channel?.name.match(/^([A-Z][a-z]+)([A-Z]\w*)$/) ?? ['', channel?.name ?? '', '']
  return (
    <header className="wrap top">
      {channel && (
        <a className="wordmark" href={`https://www.youtube.com/${channel.handle}`} target="_blank" rel="noreferrer" aria-label={`${channel.name} on YouTube`}>
          {first}<span>{second}</span>
        </a>
      )}
      <button type="button" className="top-prompts" onClick={onPrompts}>System prompts</button>
    </header>
  )
}
