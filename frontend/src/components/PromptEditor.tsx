import { useEffect, useEffectEvent, useRef, useState } from 'react'
import { count, stop, type Clock } from '../format'
import type { PromptItem } from '../types'
import type { Prompts } from '../usePrompts'
import { ResetConfirm } from './ResetConfirm'
import { VersionHistory } from './VersionHistory'
import './PromptEditor.css'

const LIMIT = 20_000

interface Props {
  item: PromptItem
  prompts: Prompts
  clock: Clock
  /** The sheet is open, so Ctrl+S means this prompt. */
  active: boolean
}

export function PromptEditor({ item, prompts, clock, active }: Props) {
  const draft = prompts.drafts[item.agent_id]
  const note = prompts.notes[item.agent_id]
  const text = draft?.text ?? item.prompt
  const dirty = draft !== undefined
  const saving = prompts.busy === item.agent_id
  const [confirming, setConfirming] = useState(false)
  const field = useRef<HTMLTextAreaElement>(null)
  const resetButton = useRef<HTMLButtonElement>(null)

  const save = () => {
    if (dirty && !saving) prompts.save(item)
  }

  const onKey = useEffectEvent((event: KeyboardEvent) => {
    if (active && (event.metaKey || event.ctrlKey) && !event.shiftKey && !event.altKey && event.key.toLowerCase() === 's') {
      event.preventDefault()
      save()
    }
  })
  useEffect(() => {
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  function closeConfirm() {
    setConfirming(false)
    resetButton.current?.focus()
  }

  function restore(version: number, prompt: string) {
    prompts.replace(item, prompt, `Version ${version} is in the editor. Save to use it.`)
    field.current?.scrollIntoView({ block: 'nearest' })
  }

  const saved = item.is_default ? 'This is the original prompt.' : `Version ${item.version}${item.updated_at ? `, saved ${clock.when(item.updated_at)}` : ''}.`

  return (
    <section className="editor" aria-labelledby="editor-role">
      <p id="editor-role" className="editor-role">{stop(item.role)}</p>
      <textarea
        ref={field}
        value={text}
        onChange={(event) => prompts.edit(item, event.target.value)}
        spellCheck={false}
        aria-label={`System prompt of the ${item.name.toLowerCase()}`}
        aria-invalid={note?.kind === 'error'}
        aria-describedby="prompt-note"
      />
      <div className="editor-actions">
        <button type="button" className="primary" aria-disabled={!dirty || saving} onClick={save} aria-keyshortcuts="Control+S Meta+S">
          {saving ? 'Saving' : 'Save'}
        </button>
        {dirty && !saving && (
          <button type="button" onClick={() => prompts.replace(item, item.prompt, 'Your change is gone.')}>Undo changes</button>
        )}
        {!item.is_default && !saving && (
          <button type="button" ref={resetButton} aria-expanded={confirming} onClick={() => setConfirming(true)}>Back to the original</button>
        )}
      </div>
      {confirming && (
        <ResetConfirm
          version={item.version}
          onCancel={closeConfirm}
          onConfirm={() => {
            closeConfirm()
            prompts.reset(item)
          }}
        />
      )}
      <p id="prompt-note" className="editor-note" data-kind={note?.kind ?? (dirty ? 'dirty' : 'clean')} role="status">
        {note?.text ?? (dirty ? 'Not saved yet.' : saved)}
        {note?.undo !== undefined && (
          <>
            {' '}
            <button type="button" className="link" onClick={() => prompts.undo(item)}>Bring my change back</button>
          </>
        )}
      </p>
      {dirty && draft.base !== item.version && (
        <p className="editor-note" data-kind="error">
          Version {item.version} was saved after you started this change. Saving replaces it.
        </p>
      )}
      {text.length > LIMIT && (
        <p className="editor-note" data-kind="error">This is {count(text.length - LIMIT)} characters too long.</p>
      )}
      <VersionHistory item={item} clock={clock} onRestore={restore} />
    </section>
  )
}
