import { useEffect, useRef, useState } from 'react'
import type { Clock } from '../format'
import { usePrompts } from '../usePrompts'
import { Icon } from './Icon'
import { PromptEditor } from './PromptEditor'
import './Prompts.css'

interface Props {
  open: boolean
  onClose: () => void
  offline: boolean
  clock: Clock
}

/** The instructions of the agents, on a sheet beside the page: rarely needed, and out of the way until then. */
export function Prompts({ open, onClose, offline, clock }: Props) {
  const prompts = usePrompts(offline)
  const [selected, setSelected] = useState('scout')
  const sheet = useRef<HTMLDialogElement>(null)
  const item = prompts.items?.find((prompt) => prompt.agent_id === selected)

  useEffect(() => {
    if (open && !sheet.current?.open) sheet.current?.showModal()
    if (!open && sheet.current?.open) sheet.current.close()
  }, [open])

  return (
    <dialog
      ref={sheet}
      className="sheet"
      aria-labelledby="sheet-title"
      onClose={onClose}
      onClick={(event) => event.target === event.currentTarget && sheet.current?.close()}
    >
      <div className="sheet-inside">
        <header className="sheet-head">
          <h2 id="sheet-title">System prompts</h2>
          <p>What each agent is told. A change counts from the next reel, and it can’t break one: the form of every answer is fixed in the code.</p>
          <button type="button" className="sheet-close" aria-label="Close" onClick={() => sheet.current?.close()}><Icon name="close" /></button>
        </header>
        {prompts.items && item ? (
          <>
            <ul className="agents" aria-label="Agents">
              {prompts.items.map(({ agent_id, name, is_default }) => (
                <li key={agent_id}>
                  <button type="button" aria-pressed={agent_id === selected} onClick={() => setSelected(agent_id)}>
                    {name}
                    <span>{prompts.drafts[agent_id] ? 'Not saved yet' : is_default ? '' : 'Changed'}</span>
                  </button>
                </li>
              ))}
            </ul>
            <PromptEditor key={item.agent_id} item={item} prompts={prompts} clock={clock} active={open} />
          </>
        ) : (
          <p role="status">{offline ? 'The prompts load once the studio answers.' : 'Loading'}</p>
        )}
      </div>
    </dialog>
  )
}
