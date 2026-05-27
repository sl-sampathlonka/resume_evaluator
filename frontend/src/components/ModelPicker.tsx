import { isProviderReady, isProviderVisible, type ProviderInfo } from '../api/client'

type Props = {
  providers: ProviderInfo[]
  provider: string
  modelId: string
  onProviderChange: (id: string) => void
  onModelChange: (id: string) => void
}

function providerSuffix(p: ProviderInfo): string {
  if (!p.enabled) return ' (disabled)'
  if (!p.configured) return ' (not configured)'
  return ''
}

export function ModelPicker({ providers, provider, modelId, onProviderChange, onModelChange }: Props) {
  const current = providers.find((p) => p.id === provider)
  const options = current?.model_options ?? []
  return (
    <div className="grid grid-two">
      <div className="field">
        <label htmlFor="provider">Soulax</label>
        <select id="provider" value={provider} onChange={(e) => onProviderChange(e.target.value)}>
          {providers.map((p) => (
            <option key={p.id} value={p.id} disabled={!isProviderVisible(p)}>
              {p.label}
              {providerSuffix(p)}
            </option>
          ))}
        </select>
        {current && !current.enabled && (
          <p className="field-note">This provider is disabled by server configuration.</p>
        )}
        {current && current.enabled && !current.configured && current.detail && (
          <p className="field-note" style={{ color: 'var(--danger)' }}>
            {current.detail}
            {current.id === 'gemini' && ' Add GOOGLE_API_KEY in .env and restart the backend.'}
          </p>
        )}
      </div>
      <div className="field">
        <label htmlFor="model-id">Model ID</label>
        <input
          id="model-id"
          type="text"
          list="model-options"
          value={modelId}
          onChange={(e) => onModelChange(e.target.value)}
          placeholder={current?.default_model_id ?? 'Model identifier'}
          disabled={!current || !isProviderVisible(current)}
        />
        <datalist id="model-options">
          {options.map((m) => (
            <option key={m} value={m} />
          ))}
        </datalist>
      </div>
    </div>
  )
}
