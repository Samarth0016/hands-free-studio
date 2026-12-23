import { clockTime, type Clock } from '../format'
import type { AppState, Call } from '../types'
import './TopBar.css'

interface Props {
  state: AppState
  clock: Clock
  offline: boolean
}

export function TopBar({ state, clock, offline }: Props) {
  const analystBusy = state.agents.some((agent) => agent.id === 'analyst' && agent.status === 'working')
  return (
    <>
      {state.demo && (
        <p className="notice">
          <span className="wrap">
            <strong>Demo mode.</strong> The script, the scenes and the voice are a stored sample. Nothing reaches YouTube.
          </span>
        </p>
      )}
      <div className="wrap topbar">
        <div className="sheet-name">
          <h1>Shorts Swarm</h1>
          <p>
            {clock.longDate()}
            <span className="zone">Times in {state.timezone}</span>
          </p>
        </div>
        <dl className="calls">
          <CallTime label="Analytics" call={state.schedule.analytics} clock={clock} running={analystBusy} />
          <CallTime label="Production" call={state.schedule.production} clock={clock} running={state.run?.status === 'running'} />
        </dl>
      </div>
      <div role="status">
        {offline && (
          <p className="wrap offline">
            Can’t reach the backend. This is how things stood at {clock.time(state.now)}. Trying again by itself.
          </p>
        )}
      </div>
    </>
  )
}

const OUTCOME = { done: 'Done', failed: 'Failed', waiting: 'Waiting since', skipped: 'Skipped', none: 'Started' }

function CallTime({ label, call, clock, running }: { label: string; call: Call; clock: Clock; running: boolean }) {
  const outcome = call.last ? `${OUTCOME[call.last_status ?? 'none']} ${clock.when(call.last)}` : 'Not run yet'
  return (
    <div>
      <dt>{label} call</dt>
      <dd>
        <span className="call-time">{clockTime(call.time)}</span>
        <span>{running ? 'Running now' : outcome}</span>
      </dd>
    </div>
  )
}
