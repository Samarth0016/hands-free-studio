import closed from '../assets/mascot-closed.webp'
import curious from '../assets/mascot-curious.webp'
import happy from '../assets/mascot-happy.webp'
import watching from '../assets/mascot-watching.webp'
import worried from '../assets/mascot-worried.webp'
import type { Mood } from '../say'
import './Mascot.css'

const FACES = { curious, watching, happy, worried, closed }

/** The channel's question mark. It shows at a glance how things are going. */
export function Mascot({ mood }: { mood: Mood }) {
  return (
    <div className="mascot" data-mood={mood} aria-hidden="true">
      {/* All faces are loaded from the start, so a new mood never waits for its picture. */}
      <div className="mascot-body">
        {Object.entries(FACES).map(([face, source]) => (
          <img key={face} data-face={face} src={source} alt="" width={456} height={922} />
        ))}
      </div>
      {mood === 'asleep' && <p className="mascot-sleep"><span>z</span><span>z</span><span>z</span></p>}
    </div>
  )
}
