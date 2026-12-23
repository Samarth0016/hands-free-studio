import { hindi } from '../format'

/** A question the way the reels show it: the word everything turns on is yellow. */
export function Question({ text }: { text: string }) {
  return (
    <span {...hindi(text)}>
      {text.split(/(\bky[uo]+n?\b|क्यों|क्यूँ)/i).map((part, index) => (index % 2 ? <em key={index}>{part}</em> : part))}
    </span>
  )
}
