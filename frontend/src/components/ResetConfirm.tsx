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
      <p id="confirm-text">Replace version {version} with the default prompt? Version {version} stays in the history.</p>
      <button type="button" className="primary" onClick={onConfirm}>Reset</button>
      <button type="button" autoFocus onClick={onCancel}>Keep version {version}</button>
    </div>
  )
}
