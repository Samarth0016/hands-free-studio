import type { Clock } from '../format'
import type { CrewMember } from '../types'
import type { Prompts } from '../usePrompts'
import { Icon } from './Icon'
import './Crew.css'

interface Props {
  /** The field's colour, which the strip hangs from. */
  tone: string
  crew: CrewMember[]
  clock: Clock
  underway: boolean
  selected: string
  onSelect: (id: string) => void
  prompts: Prompts
}

/** The pipeline as a colour script: each step lights up in its own colour as the story gets there. */
export function Crew({ tone, crew, clock, underway, selected, onSelect, prompts }: Props) {
  function select(id: string) {
    onSelect(id)
    // On narrow screens the editor sits below the whole crew, so bring it into view.
    if (window.matchMedia('(max-width: 1239px)').matches) {
      const calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches
      requestAnimationFrame(() =>
        document.getElementById('prompt-editor')?.scrollIntoView({ behavior: calm ? 'auto' : 'smooth' }),
      )
    }
  }

  return (
    <section aria-label="Crew, in the order they work">
      <div className="field" data-tone={tone}>
        <div className="wrap crew-keys">
          <p>AI agents. Select one to edit its prompt.</p>
          <p>Production workers. Plain code, no prompt.</p>
        </div>
      </div>
      <ol className="wrap crew">
        {crew.map((member) => {
          const body = <Body member={member} clock={clock} underway={underway} />
          if (member.kind === 'worker') {
            return (
              <li key={member.id} className="member worker" data-tone={member.id} data-status={member.status}>
                {body}
              </li>
            )
          }
          const isSelected = member.id === selected
          const version = prompts.items?.find((item) => item.agent_id === member.id)?.version
          return (
            <li key={member.id} className="member agent" data-tone={member.id} data-status={member.status}>
              <button
                type="button"
                aria-pressed={isSelected}
                aria-controls="prompt-editor"
                onClick={() => select(member.id)}
              >
                {body}
                <span className="member-prompt">
                  <Icon name="pencil" />
                  {prompts.drafts[member.id] ? 'Unsaved edit' : `${isSelected ? 'Editing' : 'Prompt'}${version ? ` v${version}` : ''}`}
                </span>
              </button>
            </li>
          )
        })}
      </ol>
    </section>
  )
}

/** An idle member says what it does; the others say what they are doing or did. */
function Body({ member, clock, underway }: { member: CrewMember; clock: Clock; underway: boolean }) {
  return (
    <>
      <span className="member-name">{member.name}</span>
      <span className="member-status">
        {member.status === 'done' && <Icon name="check" />}
        {member.status === 'failed' && <Icon name="alert" />}
        {member.status === 'waiting' && <Icon name="pause" />}
        {statusText(member, clock, underway)}
      </span>
      {member.status === 'idle'
        ? <span className="member-detail member-role">{member.role}</span>
        : <span className="member-detail">{member.detail}</span>}
    </>
  )
}

function statusText({ status, started_at, finished_at }: CrewMember, clock: Clock, underway: boolean): string {
  switch (status) {
    case 'working': return started_at ? `Working, ${clock.since(started_at)}` : 'Working'
    case 'done': return finished_at ? `Done ${clock.time(finished_at)}` : 'Done'
    case 'failed': return finished_at ? `Failed ${clock.time(finished_at)}` : 'Failed'
    case 'waiting': return 'Waiting'
    case 'idle': return underway ? 'Not started' : 'Idle'
  }
}
