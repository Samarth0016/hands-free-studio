import type { ModelActivity } from '../types'
import './ModelUsage.css'

export function ModelUsage({ usage }: { usage: ModelActivity }) {
  return (
    <section className="wrap model-usage" aria-labelledby="model-usage-title">
      <div className="model-usage-head">
        <h2 id="model-usage-title">AI model usage</h2>
        <div>
          <a href="https://aistudio.google.com/billing" target="_blank" rel="noreferrer">Gemini credit balance</a>
          <a href="https://aistudio.google.com/rate-limit" target="_blank" rel="noreferrer">Gemini quota</a>
        </div>
      </div>
      <dl className="model-latest">
        <div><dt>Last writing model</dt><dd>{usage.latest.text ?? 'Waiting for a response'}</dd></div>
        <div><dt>Last Gemini voice model</dt><dd>{usage.latest.speech ?? 'Waiting for a response'}</dd></div>
      </dl>
      {usage.models.length > 0 && (
        <table>
          <caption>Requests recorded by this app since midnight Pacific time</caption>
          <thead><tr><th scope="col">Model</th><th scope="col">Successful</th><th scope="col">Rate-limited</th></tr></thead>
          <tbody>
            {usage.models.map(({ mode, model, responses, limited }) => (
              <tr key={`${mode}-${model}`}><th scope="row">{model}</th><td>{responses}</td><td>{limited}</td></tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  )
}
