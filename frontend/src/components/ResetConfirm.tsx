interface Props {
  version: number
  onConfirm: () => void
  onCancel: () => void
}

export function ResetConfirm({ version, onConfirm, onCancel }: Props) {
  return (
    <div
      className="confirm"
      role="group"
      aria-labelledby="confirm-text"
      onKeyDown={(event) => event.key === 'Escape' && onCancel()}
    >
      <p id="confirm-text">Go back to the original prompt? Version {version} stays under earlier versions.</p>
      <button type="button" className="primary" onClick={onConfirm}>Go back</button>
      <button type="button" autoFocus onClick={onCancel}>Keep version {version}</button>
    </div>
  )
}
