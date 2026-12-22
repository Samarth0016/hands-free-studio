import { useCallback, useEffect, useRef, useState } from 'react'
import { fetchPrompts, RejectedError, resetPrompt, savePrompt } from './api'
import type { PromptItem } from './types'

export interface Draft {
  text: string
  /** The saved version this edit started from. */
  base: number
}

export interface Note {
  kind: 'info' | 'error'
  text: string
  /** The unsaved edit this replaced, so replacing is never final. */
  undo?: string
}

const STORE = 'shorts-swarm:drafts'

function readStoredDrafts(): Record<string, Draft> {
  try {
    return JSON.parse(localStorage.getItem(STORE) ?? '{}')
  } catch {
    return {}
  }
}

const without = <T,>(record: Record<string, T>, id: string) => {
  const { [id]: _, ...rest } = record
  return rest
}

/**
 * Saved prompts come from the backend; drafts live only here, one per agent.
 * Nothing that arrives from the backend writes to a draft.
 */
export function usePrompts(offline: boolean) {
  const [items, setItems] = useState<PromptItem[] | null>(null)
  const [drafts, setDrafts] = useState(readStoredDrafts)
  const [notes, setNotes] = useState<Record<string, Note>>({})
  const [busy, setBusy] = useState<string | null>(null)
  const latest = useRef(drafts)

  useEffect(() => {
    latest.current = drafts
    try {
      localStorage.setItem(STORE, JSON.stringify(drafts))
    } catch {
      // Private mode or a full disk: drafts still last as long as the tab.
    }
  }, [drafts])

  const load = useCallback(() => {
    fetchPrompts().then(setItems, () => {})
  }, [])

  // Load at the start, when the backend comes back, and when the tab is shown again.
  useEffect(() => {
    if (offline) return
    load()
    const retry = items ? undefined : window.setInterval(load, 5_000)
    const onVisible = () => void (document.hidden || load())
    document.addEventListener('visibilitychange', onVisible)
    return () => {
      window.clearInterval(retry)
      document.removeEventListener('visibilitychange', onVisible)
    }
  }, [offline, load, items === null])

  const note = (id: string, value: Note | null) =>
    setNotes((all) => (value ? { ...all, [id]: value } : without(all, id)))

  const accept = (item: PromptItem) =>
    setItems((all) => all?.map((old) => (old.agent_id === item.agent_id ? item : old)) ?? null)

  function setText(item: PromptItem, text: string) {
    const id = item.agent_id
    setDrafts((all) =>
      text === item.prompt ? without(all, id) : { ...all, [id]: { text, base: all[id]?.base ?? item.version } },
    )
  }

  function edit(item: PromptItem, text: string) {
    note(item.agent_id, null)
    setText(item, text)
  }

  /** Puts other text in the editor and keeps the edit it replaces. */
  function replace(item: PromptItem, text: string, message: string) {
    note(item.agent_id, { kind: 'info', text: message, undo: drafts[item.agent_id]?.text })
    setText(item, text)
  }

  function undo(item: PromptItem) {
    const previous = notes[item.agent_id]?.undo
    if (previous !== undefined) setText(item, previous)
    note(item.agent_id, null)
  }

  async function send(id: string, action: () => Promise<PromptItem>, done: (item: PromptItem) => void, failure: string) {
    if (busy) return
    setBusy(id)
    note(id, null)
    try {
      const item = await action()
      accept(item)
      done(item)
    } catch (error) {
      note(id, { kind: 'error', text: error instanceof RejectedError ? error.message : failure })
    } finally {
      setBusy(null)
    }
  }

  function save(item: PromptItem) {
    const id = item.agent_id
    const sent = drafts[id]?.text
    if (sent === undefined) return
    void send(
      id,
      () => savePrompt(id, sent),
      (saved) => {
        // Keep anything typed while the save was on its way.
        setDrafts((all) => {
          const text = all[id]?.text
          return text === undefined || text === sent || text === saved.prompt
            ? without(all, id)
            : { ...all, [id]: { text, base: saved.version } }
        })
        const newer = latest.current[id]?.text
        const more = newer !== undefined && newer !== sent ? 'What you typed since is not saved yet.' : 'Used from the next run.'
        note(id, { kind: 'info', text: `Saved as version ${saved.version}. ${more}` })
      },
      'Couldn’t save: the backend didn’t answer. Your edit is still here.',
    )
  }

  function reset(item: PromptItem) {
    const id = item.agent_id
    const undo = drafts[id]?.text
    void send(
      id,
      () => resetPrompt(id),
      (saved) => {
        setDrafts((all) => without(all, id))
        note(id, { kind: 'info', text: `Back to the default, as version ${saved.version}. Used from the next run.`, undo })
      },
      'Couldn’t reset: the backend didn’t answer. Nothing changed.',
    )
  }

  return { items, drafts, notes, busy, edit, replace, undo, save, reset }
}

export type Prompts = ReturnType<typeof usePrompts>
