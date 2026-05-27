export interface ProviderInfo {
  id: string
  label: string
  configured: boolean
  enabled: boolean
  detail?: string | null
  default_model_id?: string | null
  model_options: string[]
}

export function isProviderSelectable(p: ProviderInfo): boolean {
  return p.configured && p.enabled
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
