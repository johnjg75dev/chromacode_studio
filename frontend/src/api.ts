import type { EvaluationJob } from './evaluationTypes'
import type { ModelInfo, Profile, ReceiverStatus, StreamInfo, TrainJob } from './types'

export async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, init)
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`
    try {
      const body = await response.json()
      detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail ?? body)
    } catch { /* keep HTTP status */ }
    throw new Error(detail)
  }
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

export async function createStream(source: Blob, filename: string, profile: Profile, isText: boolean): Promise<StreamInfo> {
  const form = new FormData()
  form.append('source', source, filename)
  form.append('profile', JSON.stringify(profile))
  form.append('is_text', String(isText))
  return request<StreamInfo>('/api/streams', { method: 'POST', body: form })
}

export async function decodeBlob(blob: Blob, profile: Profile, modelId?: string): Promise<Record<string, unknown>> {
  const form = new FormData()
  form.append('image', blob, 'frame.jpg')
  form.append('profile', JSON.stringify(profile))
  if (modelId) form.append('model_id', modelId)
  return request('/api/decode/frame', { method: 'POST', body: form })
}

export async function createReceiver(profile: Profile, modelId: string | null): Promise<ReceiverStatus> {
  return request('/api/receivers', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ profile, model_id: modelId || null }),
  })
}

export async function sendReceiverFrame(receiverId: string, blob: Blob): Promise<{decode: Record<string, unknown>, receiver: ReceiverStatus}> {
  const form = new FormData()
  form.append('image', blob, 'frame.jpg')
  return request(`/api/receivers/${receiverId}/frames`, { method: 'POST', body: form })
}

export async function getModels(): Promise<ModelInfo[]> {
  return request('/api/models')
}

export async function trainModel(config: Record<string, unknown>): Promise<TrainJob> {
  return request('/api/models/train', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(config),
  })
}

export async function startEvaluation(config: Record<string, unknown>): Promise<EvaluationJob> {
  return request('/api/evaluations', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(config),
  })
}

export function websocketUrl(path: string): string {
  const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${protocol}//${location.host}${path}`
}

export function formatBytes(value: number | null | undefined): string {
  if (value == null) return '—'
  if (value < 1024) return `${value} B`
  const units = ['KiB', 'MiB', 'GiB', 'TiB']
  let scaled = value
  let index = -1
  do { scaled /= 1024; index++ } while (scaled >= 1024 && index < units.length - 1)
  return `${scaled >= 10 ? scaled.toFixed(1) : scaled.toFixed(2)} ${units[index]}`
}
