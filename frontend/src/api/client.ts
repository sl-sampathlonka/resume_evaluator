/** Display name shown in UI for all providers. */
export const SOULAX_PROVIDER_LABELS: Record<string, string> = {
  gemini: 'Soulax',
  bedrock_claude: 'Soulax',
  vllm: 'Soulax',
}

export function providerDisplayLabel(providerId: string): string {
  return SOULAX_PROVIDER_LABELS[providerId] ?? providerId
}

export interface ProviderInfo {
  id: string
  label: string
  configured: boolean
  enabled: boolean
  detail?: string | null
  default_model_id?: string | null
  model_options: string[]
}

/** Provider is shown and can be chosen in the dropdown. */
export function isProviderVisible(p: ProviderInfo): boolean {
  return p.enabled
}

/** Provider is ready to run evaluations (credentials present). */
export function isProviderReady(p: ProviderInfo): boolean {
  return p.configured && p.enabled
}

/** @deprecated Use isProviderVisible / isProviderReady */
export function isProviderSelectable(p: ProviderInfo): boolean {
  return isProviderReady(p)
}

export interface JobDescriptionInfo {
  key: string
  name: string
  text: string
  evaluation_rubric?: string | null
  is_system?: boolean
  created_at?: string | null
  updated_at?: string | null
}

export interface EvaluationMetrics {
  skills_match: number
  experience_match: number
  education_match: number
  role_fit: number
  evidence_strength?: number | null
}

export interface EvaluationScores {
  overall_score: number
  metrics: EvaluationMetrics
  recommendation: string
  strengths: string[]
  gaps: string[]
  summary: string
}

export interface EvaluationItem {
  id: string
  file_name: string
  loaded_at: string
  jd_key: string
  jd_name: string
  status: string
  scores?: EvaluationScores | null
  evaluation_summary?: string | null
  error_message?: string | null
  completed_at?: string | null
}

export interface EvaluationBatchDetail {
  id: string
  created_at: string
  provider: string
  model_id?: string | null
  custom_instructions?: string | null
  status: string
  total_items: number
  items: EvaluationItem[]
}

export interface EvaluationBatchSummary {
  id: string
  created_at: string
  provider: string
  model_id?: string | null
  status: string
  total_items: number
  completed_items: number
  failed_items: number
}

async function parseError(res: Response): Promise<string> {
  try {
    const data = await res.json()
    return data.detail ?? res.statusText
  } catch {
    return res.statusText
  }
}

export async function fetchProviders(): Promise<ProviderInfo[]> {
  const res = await fetch('/api/providers')
  if (!res.ok) throw new Error(await parseError(res))
  const data = await res.json()
  return data.providers
}

export async function fetchJds(): Promise<JobDescriptionInfo[]> {
  const res = await fetch('/api/jds')
  if (!res.ok) throw new Error(await parseError(res))
  const data = await res.json()
  return data.jds
}

export async function createJd(payload: {
  name: string
  text?: string
  evaluation_rubric?: string | null
}): Promise<JobDescriptionInfo> {
  const res = await fetch('/api/jds', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!res.ok) throw new Error(await parseError(res))
  return res.json()
}

export async function updateJd(
  key: string,
  payload: { name?: string; text?: string; evaluation_rubric?: string | null },
): Promise<JobDescriptionInfo> {
  const res = await fetch(`/api/jds/${encodeURIComponent(key)}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!res.ok) throw new Error(await parseError(res))
  return res.json()
}

export async function deleteJd(key: string): Promise<void> {
  const res = await fetch(`/api/jds/${encodeURIComponent(key)}`, { method: 'DELETE' })
  if (!res.ok) throw new Error(await parseError(res))
}

export async function submitBatch(form: FormData): Promise<{ batch_id: string; total_items: number }> {
  const res = await fetch('/api/evaluate/batch', { method: 'POST', body: form })
  if (!res.ok) throw new Error(await parseError(res))
  return res.json()
}

export async function fetchBatch(batchId: string): Promise<EvaluationBatchDetail> {
  const res = await fetch(`/api/evaluations/${batchId}`)
  if (!res.ok) throw new Error(await parseError(res))
  return res.json()
}

export async function fetchHistory(): Promise<{ batches: EvaluationBatchSummary[]; total: number }> {
  const res = await fetch('/api/evaluations?limit=50')
  if (!res.ok) throw new Error(await parseError(res))
  return res.json()
}

export interface VllmStatus {
  state: string
  container_running: boolean
  api_reachable: boolean
  model_id?: string | null
  container_name: string
  health_url: string
  message?: string | null
  load_in_progress: boolean
}

export async function fetchVllmStatus(): Promise<VllmStatus> {
  const res = await fetch('/api/vllm/status')
  if (!res.ok) throw new Error(await parseError(res))
  return res.json()
}

export async function loadVllmModel(): Promise<{ ok: boolean; message: string }> {
  const res = await fetch('/api/vllm/load', { method: 'POST' })
  if (!res.ok) throw new Error(await parseError(res))
  return res.json()
}

export async function stopVllmModel(): Promise<{ ok: boolean; message: string }> {
  const res = await fetch('/api/vllm/stop', { method: 'POST' })
  if (!res.ok) throw new Error(await parseError(res))
  return res.json()
}
