import { useCallback, useEffect, useState } from 'react'
import {
  fetchBatch,
  fetchHistory,
  fetchJds,
  fetchProviders,
  isProviderReady,
  isProviderVisible,
  submitBatch,
  updateJd,
  type EvaluationBatchDetail,
  type EvaluationBatchSummary,
  type JobDescriptionInfo,
  type ProviderInfo,
} from './api/client'
import { CvUploader } from './components/CvUploader'
import { HistoryPanel } from './components/HistoryPanel'
import { JdAdminPanel } from './components/JdAdminPanel'
import { JdSelector } from './components/JdSelector'
import { ModelPicker } from './components/ModelPicker'
import { ResultsPanel } from './components/ResultsPanel'
import { VllmControl } from './components/VllmControl'

type Tab = 'evaluate' | 'admin'

const DEFAULT_INSTRUCTIONS =
  'Apply critical scrutiny: most CVs mirror JD keywords. Require proof of skills in role context, ' +
  'measurable outcomes, and consistent seniority. Penalize buzzword stuffing and unsupported claims. ' +
  'Call out JD-copy-paste patterns explicitly in gaps.'

export default function App() {
  const [tab, setTab] = useState<Tab>('evaluate')
  const [providers, setProviders] = useState<ProviderInfo[]>([])
  const [jds, setJds] = useState<JobDescriptionInfo[]>([])
  const [selectedJdKeys, setSelectedJdKeys] = useState<string[]>([])
  const [activeJdKey, setActiveJdKey] = useState<string | null>(null)
  const [jdText, setJdText] = useState('')
  const [savedJdText, setSavedJdText] = useState('')
  const [savingJd, setSavingJd] = useState(false)
  const [files, setFiles] = useState<File[]>([])
  const [customInstructions, setCustomInstructions] = useState(DEFAULT_INSTRUCTIONS)
  const [provider, setProvider] = useState('gemini')
  const [modelId, setModelId] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [activeBatch, setActiveBatch] = useState<EvaluationBatchDetail | null>(null)
  const [activeBatchId, setActiveBatchId] = useState<string | null>(null)
  const [history, setHistory] = useState<EvaluationBatchSummary[]>([])
  const [vllmReady, setVllmReady] = useState(false)

  const jdDirty = activeJdKey !== null && jdText !== savedJdText
  const showVllmControl = provider === 'vllm'

  const reloadJds = useCallback(async () => {
    const j = await fetchJds()
    setJds(j)
    return j
  }, [])

  useEffect(() => {
    Promise.all([fetchProviders(), fetchJds(), fetchHistory()])
      .then(([p, j, h]) => {
        setProviders(p)
        setJds(j)
        setHistory(h.batches)
        const active = p.find((x) => isProviderReady(x)) ?? p.find((x) => isProviderVisible(x))
        if (active) {
          setProvider(active.id)
          setModelId(active.default_model_id ?? '')
        }
      })
      .catch((e) => setError(String(e)))
  }, [])

  const refreshHistory = useCallback(async () => {
    const h = await fetchHistory()
    setHistory(h.batches)
  }, [])

  useEffect(() => {
    if (!vllmReady) return
    fetchProviders()
      .then(setProviders)
      .catch(() => undefined)
  }, [vllmReady])

  useEffect(() => {
    if (!activeBatchId) return
    if (activeBatch?.status !== 'in_progress') return
    const timer = setInterval(async () => {
      try {
        const batch = await fetchBatch(activeBatchId)
        setActiveBatch(batch)
        if (batch.status !== 'in_progress') {
          await refreshHistory()
        }
      } catch {
        /* ignore poll errors */
      }
    }, 2500)
    return () => clearInterval(timer)
  }, [activeBatchId, activeBatch?.status, refreshHistory])

  const setActiveJd = (key: string, text: string) => {
    setActiveJdKey(key)
    setJdText(text)
    setSavedJdText(text)
  }

  const handleAddJd = (key: string) => {
    if (selectedJdKeys.includes(key)) return
    setSelectedJdKeys((prev) => [...prev, key])
    const jd = jds.find((j) => j.key === key)
    if (jd) setActiveJd(key, jd.text)
  }

  const handleRemoveJd = (key: string) => {
    setSelectedJdKeys((prev) => {
      const next = prev.filter((k) => k !== key)
      if (activeJdKey === key) {
        const fallback = next[0] ?? null
        setActiveJdKey(fallback)
        const jd = jds.find((j) => j.key === fallback)
        setJdText(jd?.text ?? '')
        setSavedJdText(jd?.text ?? '')
      }
      return next
    })
  }

  const handleSaveJd = async () => {
    if (!activeJdKey) return
    setSavingJd(true)
    setError(null)
    try {
      const updated = await updateJd(activeJdKey, { text: jdText })
      setJds((prev) => prev.map((j) => (j.key === updated.key ? updated : j)))
      setSavedJdText(updated.text)
    } catch (e) {
      setError(String(e))
    } finally {
      setSavingJd(false)
    }
  }

  const saveActiveJdIfDirty = async () => {
    if (!activeJdKey || !jdDirty) return
    const updated = await updateJd(activeJdKey, { text: jdText })
    setJds((prev) => prev.map((j) => (j.key === updated.key ? updated : j)))
    setSavedJdText(updated.text)
  }

  const handleProviderChange = (id: string) => {
    setProvider(id)
    const p = providers.find((x) => x.id === id)
    if (p?.default_model_id) setModelId(p.default_model_id)
  }

  const loadBatch = async (batchId: string) => {
    const batch = await fetchBatch(batchId)
    setActiveBatchId(batchId)
    setActiveBatch(batch)
    setTab('evaluate')
  }

  const selectedJdsHaveText = selectedJdKeys.every((key) => {
    const jd = jds.find((j) => j.key === key)
    if (key === activeJdKey && jdText.trim()) return true
    return Boolean(jd?.text.trim())
  })

  const currentProvider = providers.find((p) => p.id === provider)
  const providerOk = currentProvider && isProviderReady(currentProvider)
  const vllmBlocked = provider === 'vllm' && !vllmReady
  const canSubmit =
    files.length > 0 &&
    selectedJdKeys.length > 0 &&
    selectedJdsHaveText &&
    providerOk &&
    !vllmBlocked

  const handleSubmit = async () => {
    setError(null)
    setLoading(true)
    try {
      await saveActiveJdIfDirty()

      const form = new FormData()
      files.forEach((f) => form.append('files', f))
      selectedJdKeys.forEach((k) => form.append('jd_keys', k))
      form.append('provider', provider)
      if (modelId.trim()) form.append('model_id', modelId.trim())
      if (customInstructions.trim()) form.append('custom_instructions', customInstructions.trim())

      const created = await submitBatch(form)
      const batch = await fetchBatch(created.batch_id)
      setActiveBatchId(created.batch_id)
      setActiveBatch(batch)
      await refreshHistory()
    } catch (e) {
      setError(String(e))
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="app">
      <header className="app-header">
        <div className="app-header__top">
          <div className="app-brand">
            <div className="app-brand__mark" aria-hidden="true">
              CV
            </div>
            <div className="app-brand__text">
              <h1>Soulax CV Evaluation</h1>
              <p>Batch-evaluate resumes against job descriptions with per-role rubrics.</p>
            </div>
          </div>
          <span className="app-tag">Multi-JD · SQLite history</span>
        </div>
        <nav className="app-tabs" aria-label="Main">
          <button
            type="button"
            className={`app-tabs__btn ${tab === 'evaluate' ? 'app-tabs__btn--active' : ''}`}
            onClick={() => setTab('evaluate')}
          >
            Evaluate
          </button>
          <button
            type="button"
            className={`app-tabs__btn ${tab === 'admin' ? 'app-tabs__btn--active' : ''}`}
            onClick={() => setTab('admin')}
          >
            Manage JDs
          </button>
        </nav>
      </header>

      {error && (
        <div className="alert" role="alert">
          <strong>Error</strong>
          {error}
        </div>
      )}

      {tab === 'admin' ? (
        <JdAdminPanel
          jds={jds}
          onJdsChange={(next) => {
            setJds(next)
            reloadJds().catch(() => undefined)
          }}
          onError={setError}
        />
      ) : (
        <>
          <section className="card">
            <div className="card__header">
              <h2 className="card__title">New evaluation</h2>
            </div>
            <JdSelector
              jds={jds}
              selectedKeys={selectedJdKeys}
              activeJdKey={activeJdKey}
              jdText={jdText}
              jdDirty={jdDirty}
              savingJd={savingJd}
              onAddJd={handleAddJd}
              onRemoveJd={handleRemoveJd}
              onActiveJdKeyChange={(key) => {
                const jd = jds.find((j) => j.key === key)
                if (jd) setActiveJd(key, jd.text)
              }}
              onJdTextChange={setJdText}
              onSaveJd={handleSaveJd}
            />
            <CvUploader files={files} onFilesChange={setFiles} />
            <div className="field" style={{ marginTop: '16px' }}>
              <label htmlFor="instructions">Global evaluation instructions (optional)</label>
              <textarea
                id="instructions"
                value={customInstructions}
                onChange={(e) => setCustomInstructions(e.target.value)}
                rows={3}
              />
              <p className="field-note">Appended to each JD&apos;s rubric during evaluation.</p>
            </div>
            <ModelPicker
              providers={providers}
              provider={provider}
              modelId={modelId}
              onProviderChange={handleProviderChange}
              onModelChange={setModelId}
            />
            <VllmControl visible={showVllmControl} onStatusChange={setVllmReady} />
            {vllmBlocked && (
              <p className="field-note" style={{ color: 'var(--danger)', marginTop: '8px' }}>
                Load Soulax before running evaluation.
              </p>
            )}
            <div className="toolbar toolbar--sticky" style={{ marginTop: '20px' }}>
              <button
                type="button"
                className="btn btn--primary"
                disabled={!canSubmit || loading}
                onClick={handleSubmit}
              >
                {loading && <span className="spinner" aria-hidden="true" />}
                Run evaluation
              </button>
              {selectedJdKeys.length > 0 && files.length > 0 && (
                <span className="field-note">
                  {files.length} CV(s) × {selectedJdKeys.length} JD(s) ={' '}
                  {files.length * selectedJdKeys.length} evaluations
                </span>
              )}
            </div>
          </section>

          <ResultsPanel batch={activeBatch} />

          <HistoryPanel
            history={history}
            activeBatchId={activeBatchId}
            onSelect={loadBatch}
            detail={activeBatch}
          />
        </>
      )}
    </div>
  )
}
