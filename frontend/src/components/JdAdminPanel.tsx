import { useMemo, useState } from 'react'
import { createJd, deleteJd, updateJd, type JobDescriptionInfo } from '../api/client'

type Props = {
  jds: JobDescriptionInfo[]
  onJdsChange: (jds: JobDescriptionInfo[]) => void
  onError: (message: string | null) => void
}

const EMPTY_FORM = {
  name: '',
  text: '',
  evaluation_rubric: '',
}

export function JdAdminPanel({ jds, onJdsChange, onError }: Props) {
  const [selectedKey, setSelectedKey] = useState<string | null>(null)
  const [creating, setCreating] = useState(false)
  const [saving, setSaving] = useState(false)
  const [form, setForm] = useState(EMPTY_FORM)

  const selected = useMemo(
    () => (selectedKey ? jds.find((j) => j.key === selectedKey) ?? null : null),
    [jds, selectedKey],
  )

  const loadForm = (jd: JobDescriptionInfo | null) => {
    if (!jd) {
      setForm(EMPTY_FORM)
      return
    }
    setForm({
      name: jd.name,
      text: jd.text,
      evaluation_rubric: jd.evaluation_rubric ?? '',
    })
  }

  const handleSelect = (key: string) => {
    setCreating(false)
    setSelectedKey(key)
    const jd = jds.find((j) => j.key === key)
    loadForm(jd ?? null)
  }

  const handleCreateNew = () => {
    setCreating(true)
    setSelectedKey(null)
    setForm(EMPTY_FORM)
  }

  const refreshJds = async () => {
    const res = await fetch('/api/jds')
    if (!res.ok) throw new Error('Failed to reload JDs')
    const data = await res.json()
    onJdsChange(data.jds)
    return data.jds as JobDescriptionInfo[]
  }

  const handleSave = async () => {
    onError(null)
    setSaving(true)
    try {
      if (creating) {
        const created = await createJd({
          name: form.name.trim(),
          text: form.text,
          evaluation_rubric: form.evaluation_rubric.trim() || null,
        })
        const next = await refreshJds()
        setCreating(false)
        setSelectedKey(created.key)
        loadForm(next.find((j) => j.key === created.key) ?? created)
      } else if (selectedKey) {
        const updated = await updateJd(selectedKey, {
          name: form.name.trim(),
          text: form.text,
          evaluation_rubric: form.evaluation_rubric.trim() || null,
        })
        onJdsChange(jds.map((j) => (j.key === updated.key ? updated : j)))
      }
    } catch (e) {
      onError(String(e))
    } finally {
      setSaving(false)
    }
  }

  const handleDelete = async () => {
    if (!selectedKey || selected?.is_system) return
    if (!window.confirm(`Delete JD "${selected?.name}"? This cannot be undone.`)) return
    onError(null)
    setSaving(true)
    try {
      await deleteJd(selectedKey)
      const next = await refreshJds()
      setSelectedKey(next[0]?.key ?? null)
      loadForm(next[0] ?? null)
      setCreating(false)
    } catch (e) {
      onError(String(e))
    } finally {
      setSaving(false)
    }
  }

  return (
    <section className="card">
      <div className="card__header">
        <h2 className="card__title">Manage job descriptions</h2>
        <button type="button" className="btn btn--primary btn--sm" onClick={handleCreateNew}>
          + New JD
        </button>
      </div>
      <p className="field-note">
        Create custom roles, edit JD text, and set per-role evaluation rubrics. System roles cannot be deleted.
      </p>

      <div className="admin-layout">
        <div className="admin-list">
          <table className="history-table">
            <thead>
              <tr>
                <th>Role</th>
                <th>Type</th>
              </tr>
            </thead>
            <tbody>
              {jds.map((jd) => (
                <tr
                  key={jd.key}
                  className={jd.key === selectedKey && !creating ? 'history-table__row--active' : ''}
                  onClick={() => handleSelect(jd.key)}
                >
                  <td>
                    <strong>{jd.name}</strong>
                    <div className="field-note">{jd.key}</div>
                  </td>
                  <td>
                    <span className={`badge ${jd.is_system ? '' : 'badge--ok'}`}>
                      {jd.is_system ? 'system' : 'custom'}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="admin-editor">
          {(creating || selectedKey) && (
            <>
              <div className="field">
                <label htmlFor="admin-jd-name">Display name</label>
                <input
                  id="admin-jd-name"
                  type="text"
                  value={form.name}
                  onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
                  placeholder="e.g. For ML Engineer"
                />
              </div>
              <div className="field">
                <label htmlFor="admin-jd-text">Job description</label>
                <textarea
                  id="admin-jd-text"
                  value={form.text}
                  onChange={(e) => setForm((f) => ({ ...f, text: e.target.value }))}
                  rows={10}
                  placeholder="Responsibilities, requirements, nice-to-haves…"
                />
              </div>
              <div className="field">
                <label htmlFor="admin-jd-rubric">Evaluation rubric (per-role)</label>
                <textarea
                  id="admin-jd-rubric"
                  value={form.evaluation_rubric}
                  onChange={(e) => setForm((f) => ({ ...f, evaluation_rubric: e.target.value }))}
                  rows={5}
                  placeholder="How should the model score CVs for this specific role?"
                />
                <p className="field-note">
                  Applied automatically when evaluating against this JD. Batch-level instructions are appended on top.
                </p>
              </div>
              <div className="toolbar">
                <button
                  type="button"
                  className="btn btn--primary"
                  disabled={saving || !form.name.trim()}
                  onClick={handleSave}
                >
                  {saving && <span className="spinner" aria-hidden="true" />}
                  {creating ? 'Create JD' : 'Save changes'}
                </button>
                {!creating && selectedKey && !selected?.is_system && (
                  <button
                    type="button"
                    className="btn btn--danger"
                    disabled={saving}
                    onClick={handleDelete}
                  >
                    Delete
                  </button>
                )}
              </div>
            </>
          )}
          {!creating && !selectedKey && (
            <p className="field-note">Select a JD from the list or create a new one.</p>
          )}
        </div>
      </div>
    </section>
  )
}
