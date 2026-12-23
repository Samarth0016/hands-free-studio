import { useEffect, useRef } from 'react'
import type { Run, Scene } from '../types'
import { Question } from './Question'
import './Making.css'

/** The reel while it is made: first the questions that compete, then its scenes, which light up as they are filmed. */
export function Making({ run }: { run: Run }) {
  if (run.scenes.length) return <Storyboard scenes={run.scenes} />
  if (!run.ideas.length) return null
  return (
    <ul className="wrap ideas" aria-label="Questions that compete">
      {run.ideas.map((idea) => <li key={idea}><Question text={idea} /></li>)}
    </ul>
  )
}

function Storyboard({ scenes }: { scenes: Scene[] }) {
  const board = useRef<HTMLOListElement>(null)
  const here = scenes.findIndex((scene) => scene.filmed < 1)

  // On a phone the board is wider than the screen: keep the scene that is being filmed in view.
  useEffect(() => {
    const tile = board.current?.children[here]
    if (board.current && tile instanceof HTMLElement) {
      board.current.scrollTo({ left: tile.offsetLeft - board.current.clientWidth / 2 + tile.clientWidth / 2, behavior: 'smooth' })
    }
  }, [here])

  return (
    <ol className="wrap board" ref={board} aria-label="Scenes of this reel" tabIndex={0} style={{ '--scenes': scenes.length }}>
      {scenes.map((scene, index) => (
        <li key={index} style={{ '--filmed': `${scene.filmed * 100}%`, '--turn': index }}>
          <div className="frame" data-filming={scene.filmed > 0 && scene.filmed < 1}>
            {scene.picture ? (
              <>
                <img src={scene.picture} alt="" />
                <img src={scene.picture} alt="" className="lit" />
              </>
            ) : (
              <span>{index + 1}</span>
            )}
          </div>
          <p>{scene.text}</p>
        </li>
      ))}
    </ol>
  )
}
