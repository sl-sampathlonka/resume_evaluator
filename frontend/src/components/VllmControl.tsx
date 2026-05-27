import { useCallback, useEffect, useState } from 'react'
import {
  fetchVllmStatus,
  loadVllmModel,
  stopVllmModel,
  type VllmStatus,
} from '../api/client'

type Props = {
  visible: boolean
  onStatusChange?: (reachable: boolean) => void
}

function stateLabel(state: string): string {
  switch (state) {
    case 'running':
      return 'Running'
    case 'starting':
      return 'Starting…'
    case 'unhealthy':
      return 'Unhealthy'
    default:
      return 'Stopped'
  }
}

export function VllmControl({ visible, onStatusChange }: Props) {
  const [status, setStatus] = useState<VllmStatus | null>(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const refresh = useCallback(async () => {
    try {
      const st = await fetchVllmStatus()
      setStatus(st)
      onStatusChange?.(st.api_reachable)
      setError(null)
    } catch (e) {
      setError(String(e))
    }
  }, [onStatusChange])

  useEffect(() => {
    if (!visible) return
    refresh()
    const timer = setInterval(refresh, 5000)
    return () => clearInterval(timer)
  }, [visible, refresh])

  if (!visible) return null

  const canLoad =
    status &&
    !busy &&
    !status.load_in_progress &&
    status.state !== 'running' &&
    !status.api_reachable
  const canStop = status && !busy && (status.container_running || status.api_reachable)

  const handleLoad = async () => {
    setBusy(true)
    setMessage(null)
    setError(null)
    try {
      const res = await loadVllmModel()
      setMessage(res.message)
      await refresh()
    } catch (e) {
      setError(String(e))
    } finally {
      setBusy(false)
    }
  }

  const handleStop = async () => {
    if (
      !window.confirm(
        'Stop the vLLM model? Running evaluations will fail until you load it again.',
      )
    ) {
      return
    }
    setBusy(true)
    setMessage('Stopping model… this can take up to a minute.')
    setError(null)
    try {
      const res = await stopVllmModel()
      setMessage(res.message)
      await refresh()
    } catch (e) {
      const msg = String(e)
      setError(msg.includes('SUDO_PASSWORD') ? msg : `${msg} If this persists, set SUDO_PASSWORD in .env and restart the backend.`)
      setMessage(null)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="vllm-control">
      <div className="vllm-control__header">
        <h3 className="vllm-control__title">Soulax</h3>
        {status && (
          <span className={`vllm-control__badge vllm-control__badge--${status.state}`}>
            {stateLabel(status.state)}
          </span>
        )}
      </div>
      {status?.message && <p className="field-note">{status.message}</p>}
      {status?.model_id && status.api_reachable && (
        <p className="field-note">
          Model: <code>{status.model_id}</code>
        </p>
      )}
      {message && <p className="field-note" style={{ color: 'var(--success)' }}>{message}</p>}
      {error && <p className="field-note" style={{ color: 'var(--danger)' }}>{error}</p>}
      <div className="toolbar" style={{ marginTop: '12px' }}>
        <button
          type="button"
          className="btn btn--secondary"
          disabled={!canLoad}
          onClick={handleLoad}
        >
          {busy && status?.load_in_progress ? 'Loading…' : 'Load model'}
        </button>
        <button
          type="button"
          className="btn btn--secondary"
          disabled={!canStop || busy}
          onClick={handleStop}
        >
          {busy ? 'Stopping…' : 'Stop model'}
        </button>
        <button type="button" className="btn btn--ghost" disabled={busy} onClick={() => refresh()}>
          Refresh
        </button>
      </div>
    </div>
  )
}
