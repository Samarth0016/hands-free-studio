import { capitalise, hindi, type Clock } from '../format'
import type { Candidate, Run } from '../types'
import './Drafts.css'

export function Drafts({ run, clock }: { run: Run | null; clock: Clock }) {
  const candidates = run?.candidates ?? []
  const day = run ? clock.dayName(run.date) : 'today'
  return (
    <section className="drafts" aria-labelledby="drafts-title">
      <h2 id="drafts-title">
        {/^\d/.test(day) ? `Scripts for ${day}` : `${capitalise(day)}’s scripts`}
      </h2>
      {candidates.length === 0 ? (
        <p className="empty">None yet. The writer answers several questions, the critic checks the facts, scores each script out of 10 and picks one.</p>
      ) : (
        <ol>
          {candidates.map((candidate, index) => <Draft key={index} candidate={candidate} />)}
        </ol>
      )}
    </section>
  )
}

function Draft({ candidate: { title, premise, score, chosen } }: { candidate: Candidate }) {
  return (
    <li className={chosen ? 'chosen' : undefined}>
      <p className="score">
        {score === null ? (
          <span className="unscored">Not scored yet</span>
        ) : (
          <>
            <strong>{score.toFixed(1)}</strong>
            <span>out of 10</span>
            <span className="scale" aria-hidden="true"><i style={{ width: `${score * 10}%` }} /></span>
          </>
        )}
      </p>
      <div>
        <h3 {...hindi(title)}>{title || 'Untitled script'}</h3>
        <p {...hindi(premise)}>{premise}</p>
        {chosen && <p className="chosen-note">Chosen by the critic</p>}
      </div>
    </li>
  )
}
