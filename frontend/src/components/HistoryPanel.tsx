import { providerDisplayLabel, type EvaluationBatchDetail, type EvaluationBatchSummary } from '../api/client'

type Props = {
  history: EvaluationBatchSummary[]
  activeBatchId: string | null
  onSelect: (batchId: string) => void
  detail: EvaluationBatchDetail | null
}

function statusBadge(status: string) {
  if (status === 'done') return 'badge badge--ok'
  if (status === 'failed') return 'badge badge--bad'
  return 'badge'
}

export function HistoryPanel({ history, activeBatchId, onSelect, detail }: Props) {
  if (history.length === 0) return null

  return (
    <section className="card">
      <div className="card__header">
        <h2 className="card__title">History</h2>
      </div>
      <div className="history-table-wrap">
        <table className="history-table">
          <thead>
            <tr>
              <th>Time</th>
              <th>Soulax</th>
              <th>Items</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {history.map((b) => (
              <tr
                key={b.id}
                className={b.id === activeBatchId ? 'history-table__row--active' : ''}
                onClick={() => onSelect(b.id)}
              >
                <td>{new Date(b.created_at).toLocaleString()}</td>
                <td>{providerDisplayLabel(b.provider)}</td>
                <td>
                  {b.completed_items}/{b.total_items}
                  {b.failed_items > 0 && ` (${b.failed_items} failed)`}
                </td>
                <td>
                  <span className={statusBadge(b.status)}>{b.status.replace('_', ' ')}</span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {detail && activeBatchId && (
        <div style={{ marginTop: '16px' }}>
          <p className="field-note">Batch detail — per-file scores shown in results above when selected.</p>
          <ul className="file-list">
            {detail.items.map((item) => (
              <li key={item.id} className="file-row">
                <div className="file-row__meta">
                  <div className="file-row__name">{item.file_name}</div>
                  <div className="field-note">
                    {item.jd_name} · {item.status}
                    {item.scores ? ` · score ${item.scores.overall_score}` : ''}
                  </div>
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}
