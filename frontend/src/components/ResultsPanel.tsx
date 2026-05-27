import type { EvaluationBatchDetail } from '../api/client'

type Props = {
  batch: EvaluationBatchDetail | null
}

function statusBadge(status: string) {
  if (status === 'done') return 'badge badge--ok'
  if (status === 'failed') return 'badge badge--bad'
  return 'badge'
}

function metricBar(label: string, value: number, highlight = false) {
  const lowEvidence = highlight && value < 50
  return (
    <div key={label} className={`metric-row ${highlight ? 'metric-row--highlight' : ''}`}>
      <div className="metric-row__label">{label}</div>
      <div className="metric-row__bar">
        <div
          className={`metric-row__fill ${lowEvidence ? 'metric-row__fill--warn' : ''}`}
          style={{ width: `${value}%` }}
        />
      </div>
      <div className={`metric-row__value ${lowEvidence ? 'metric-row__value--warn' : ''}`}>{value}</div>
    </div>
  )
}

export function ResultsPanel({ batch }: Props) {
  if (!batch) return null

  const done = batch.items.filter((i) => i.status === 'done').length
  const failed = batch.items.filter((i) => i.status === 'failed').length
  const inProgress = batch.items.filter((i) => i.status === 'in_progress').length

  return (
    <section className="card" aria-live="polite">
      <div className="card__header">
        <h2 className="card__title">Evaluation results</h2>
        <span className={statusBadge(batch.status)}>{batch.status.replace('_', ' ')}</span>
      </div>
      <p className="result-meta">
        {done}/{batch.total_items} complete
        {inProgress > 0 && ` · ${inProgress} in progress`}
        {failed > 0 && ` · ${failed} failed`}
      </p>
      <div className="results-grid">
        {batch.items.map((item) => (
          <article key={item.id} className="score-card">
            <header className="score-card__head">
              <div>
                <strong>{item.file_name}</strong>
                <div className="field-note">{item.jd_name}</div>
              </div>
              <span className={statusBadge(item.status)}>{item.status.replace('_', ' ')}</span>
            </header>
            {item.scores && (
              <>
                <div className="score-card__overall">{item.scores.overall_score}</div>
                <div className="score-card__rec">{item.scores.recommendation.replace('_', ' ')}</div>
                {item.scores.metrics.evidence_strength != null &&
                  metricBar('Evidence strength', item.scores.metrics.evidence_strength, true)}
                {item.scores.metrics.evidence_strength != null &&
                  item.scores.metrics.evidence_strength < 50 && (
                    <p className="field-note metric-row__warn-note">
                      Low evidence — claims may mirror the JD without proof in role context.
                    </p>
                  )}
                {metricBar('Skills', item.scores.metrics.skills_match)}
                {metricBar('Experience', item.scores.metrics.experience_match)}
                {metricBar('Education', item.scores.metrics.education_match)}
                {metricBar('Role fit', item.scores.metrics.role_fit)}
                {item.scores.strengths.length > 0 && (
                  <div className="score-card__section">
                    <strong>Strengths</strong>
                    <ul>{item.scores.strengths.map((s, i) => <li key={i}>{s}</li>)}</ul>
                  </div>
                )}
                {item.scores.gaps.length > 0 && (
                  <div className="score-card__section">
                    <strong>Gaps &amp; red flags</strong>
                    <ul>{item.scores.gaps.map((g, i) => <li key={i}>{g}</li>)}</ul>
                  </div>
                )}
                <p className="score-card__summary">{item.scores.summary}</p>
              </>
            )}
            {item.error_message && <p className="alert">{item.error_message}</p>}
          </article>
        ))}
      </div>
    </section>
  )
}
