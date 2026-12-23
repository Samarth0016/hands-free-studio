import './MakeButton.css'

interface Props {
  label: string
  /** What is going on and how far it is, while a reel is made. */
  progress: { doing: string; percent: number } | null
  onPress: () => void
  /** Tells the mascot where to look. */
  onNear: (near: boolean) => void
}

/** The one button. Pressing it turns it into the progress of the reel, in the same place. */
export function MakeButton({ label, progress, onPress, onNear }: Props) {
  const words = progress && (
    <>
      <span className="make-doing">{progress.doing}</span>
      <span>{progress.percent}%</span>
    </>
  )
  return (
    <button
      type="button"
      className="make"
      data-making={progress !== null}
      aria-disabled={progress !== null}
      onClick={() => progress || onPress()}
      onPointerEnter={() => onNear(true)}
      onPointerLeave={() => onNear(false)}
      onFocus={() => onNear(true)}
      onBlur={() => onNear(false)}
    >
      {words ? (
        <>
          <span className="make-words">{words}</span>
          {/* The same words once more in dark on the yellow part, so they can be read on both sides of its edge. */}
          <span className="make-words make-filled" aria-hidden="true" style={{ '--percent': `${progress.percent}%` }}>
            {words}
          </span>
        </>
      ) : (
        label
      )}
    </button>
  )
}
