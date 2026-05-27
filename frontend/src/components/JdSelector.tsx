import type { JobDescriptionInfo } from '../api/client'

type Props = {
  jds: JobDescriptionInfo[]
  selectedKeys: string[]
  activeJdKey: string | null
  jdText: string
  jdDirty: boolean
  savingJd: boolean
  onAddJd: (key: string) => void
  onRemoveJd: (key: string) => void
  onActiveJdKeyChange: (key: string) => void
  onJdTextChange: (text: string) => void
  onSaveJd: () => void
}

export function JdSelector({
  jds,
  selectedKeys,
  activeJdKey,
  jdText,
  jdDirty,
  savingJd,
  onAddJd,
  onRemoveJd,
  onActiveJdKeyChange,
  onJdTextChange,
  onSaveJd,
}: Props) {
  const activeJd = activeJdKey ? jds.find((j) => j.key === activeJdKey) : null
  const selectable = jds.filter((j) => j.text.trim())

  const handleSelectChange = (e: React.ChangeEvent<HTMLSelectElement>) => {
    const key = e.target.value
    if (!key) return
    onAddJd(key)
    onActiveJdKeyChange(key)
    const jd = jds.find((j) => j.key === key)
    if (jd) onJdTextChange(jd.text)
    e.target.value = ''
  }

  return (
    <div className="field">
      <label htmlFor="jd-select">Job descriptions</label>
      <select id="jd-select" onChange={handleSelectChange} defaultValue="">
        <option value="" disabled>
          Add a JD…
        </option>
        {selectable.map((jd) => (
          <option key={jd.key} value={jd.key} disabled={selectedKeys.includes(jd.key)}>
            {jd.name}
            {jd.is_system ? '' : ' (custom)'}
          </option>
        ))}
      </select>
      {selectedKeys.length > 0 && (
        <div className="field-row" style={{ marginTop: '10px' }}>
          {selectedKeys.map((key) => {
            const jd = jds.find((j) => j.key === key)
            const isActive = key === activeJdKey
            return (
              <button
                key={key}
                type="button"
                className={`badge ${isActive ? 'badge--ok' : ''}`}
                style={{ cursor: 'pointer', border: isActive ? undefined : '1px dashed var(--border)' }}
                onClick={() => {
                  onActiveJdKeyChange(key)
                  if (jd) onJdTextChange(jd.text)
                }}
              >
                {jd?.name ?? key}
                <span
                  role="button"
                  tabIndex={0}
                  style={{ marginLeft: '6px' }}
                  onClick={(e) => {
                    e.stopPropagation()
                    onRemoveJd(key)
                  }}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      e.stopPropagation()
                      onRemoveJd(key)
                    }
                  }}
                  aria-label={`Remove ${jd?.name}`}
                >
                  ×
                </span>
              </button>
            )
          })}
        </div>
      )}
      <p className="field-note">
        JDs load from the database. Use <strong>Manage JDs</strong> to create roles or edit rubrics.
      </p>
      {activeJdKey && (
        <>
          <label htmlFor="jd-text" className="field-label" style={{ marginTop: '12px' }}>
            {activeJd?.name ?? activeJdKey} — preview / quick edit
          </label>
          {activeJd?.evaluation_rubric && (
            <p className="field-note">
              Rubric: {activeJd.evaluation_rubric.slice(0, 120)}
              {activeJd.evaluation_rubric.length > 120 ? '…' : ''}
            </p>
          )}
          <textarea
            id="jd-text"
            value={jdText}
            onChange={(e) => onJdTextChange(e.target.value)}
            placeholder="Select a JD above…"
            rows={6}
          />
          <div className="field-row" style={{ marginTop: '10px' }}>
            <button
              type="button"
              className="btn btn--primary btn--sm"
              disabled={!jdDirty || savingJd || !activeJdKey}
              onClick={onSaveJd}
            >
              {savingJd && <span className="spinner" aria-hidden="true" />}
              Save JD text
            </button>
            {jdDirty && <span className="field-note">Unsaved changes</span>}
          </div>
        </>
      )}
    </div>
  )
}
