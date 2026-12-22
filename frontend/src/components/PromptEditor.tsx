import { useEffect, useEffectEvent, useRef, useState } from 'react'
import { count, type Clock } from '../format'
import type { PromptItem } from '../types'
import type { Prompts } from '../usePrompts'
import { ResetConfirm } from './ResetConfirm'
import { VersionHistory } from './VersionHistory'
import './PromptEditor.css'

const LIMIT = 20_000
const IS_MAC = /Mac|iPhone|iPad/.test(navigator.userAgent)

interface Props {
  item: PromptItem
  prompts: Prompts
  clock: Clock
}

export function PromptEditor({ item, prompts, clock }: Props) {
  const draft = prompts.drafts[item.agent_id]
  const note = prompts.notes[item.agent_id]
  const text = draft?.text ?? item.prompt
  const dirty = draft !== undefined
  const saving = prompts.busy === item.agent_id
  const failed = note?.kind === 'error'
  const [confirming, setConfirming] = useState(false)
  const field = useRef<HTMLTextAreaElement>(null)
  const resetButton = useRef<HTMLButtonElement>(null)

  const save = () => {
    if (dirty && !saving) prompts.save(item)
  }

  const onKey = useEffectEvent((event: KeyboardEvent) => {
    if ((event.metaKey || event.ctrlKey) && !event.shiftKey && !event.altKey && event.key.toLowerCase() === 's') {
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

  return (
    <section className="editor" id="prompt-editor" aria-labelledby="editor-name" data-tone={item.agent_id}>
      <div className="wrap editor-grid">
        <div className="editor-about">
          <h2 id="editor-name">{item.name}</h2>
          <p className="editor-role">{item.role}</p>
          <p>
            {item.version === 0
              ? 'The default prompt.'
              : `Version ${item.version}, ${item.is_default ? 'the default prompt' : 'edited from the default'}.`}
            {item.updated_at && ` Saved ${clock.when(item.updated_at)}.`}
          </p>
          <p>Edits apply from the next run. The output format is protected in code, so an edit can’t break the pipeline.</p>
        </div>

        <div className="editor-main">
          <div className="editor-label">
            <label htmlFor="prompt-text">System prompt</label>
            <span className={text.length > LIMIT ? 'over' : undefined}>
              {count(text.length)} of {count(LIMIT)} characters
            </span>
          </div>
          <textarea
            id="prompt-text"
            ref={field}
            value={text}
            onChange={(event) => prompts.edit(item, event.target.value)}
            spellCheck={false}
            aria-invalid={failed}
            aria-describedby="prompt-note"
          />
          <div className="editor-actions">
            <button type="button" className="primary" aria-disabled={!dirty || saving} onClick={save} aria-keyshortcuts="Control+S Meta+S">
              {saving ? 'Saving' : 'Save'}
              <kbd>{IS_MAC ? '⌘S' : 'Ctrl S'}</kbd>
            </button>
            <button
              type="button"
              aria-disabled={!dirty || saving}
              onClick={() => dirty && !saving && prompts.replace(item, item.prompt, 'Edit discarded.')}
            >
              Discard
            </button>
            <button
              type="button"
              ref={resetButton}
              className="reset"
              aria-expanded={confirming}
              aria-disabled={item.is_default || saving}
              onClick={() => !item.is_default && !saving && setConfirming(true)}
            >
              Reset to default
            </button>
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
            {note?.text ?? (dirty ? 'Unsaved edit. It stays here while you look at other agents.' : 'No unsaved edits.')}
            {note?.undo !== undefined && (
              <button type="button" className="link" onClick={() => prompts.undo(item)}>
                Bring my edit back
              </button>
            )}
          </p>
          {dirty && draft.base !== item.version && (
            <p className="editor-note" data-kind="error">
              Version {item.version} was saved after you started this edit. Saving replaces it.
            </p>
          )}
        </div>

        <VersionHistory item={item} clock={clock} onRestore={restore} />
      </div>
    </section>
  )
}
