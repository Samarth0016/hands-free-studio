const PATHS = {
  play: 'M5.5 3.4v9.2L12.8 8z',
  out: 'M6.5 3.5h-3v9h9v-3M9.5 3h3.5v3.5M13 3 7.5 8.5',
  close: 'M4 4l8 8M12 4l-8 8',
  lock: 'M4.5 7.5h7v5h-7zM5.75 7.5V5.25a2.25 2.25 0 0 1 4.5 0V7.5',
  clock: 'M8 2.25a5.75 5.75 0 1 0 0 11.5 5.75 5.75 0 0 0 0-11.5zM8 4.75V8l2.25 1.5',
}

export function Icon({ name }: { name: keyof typeof PATHS }) {
  return (
    <svg className={`icon icon-${name}`} viewBox="0 0 16 16" aria-hidden="true">
      <path d={PATHS[name]} />
    </svg>
  )
}
