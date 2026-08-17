export type ECC = 'L' | 'M' | 'Q' | 'H'
export type Shape = 'solid' | 'circle' | 'diamond' | 'triangle' | 'cross' | 'ring' | 'gradient' | 'stripes'

export interface Profile {
  version: 1 | 2 | 3 | 4
  ecc: ECC
  mask: number
  palette: string[]
  cell_px: number
  quiet_zone: number
  shape: Shape
}

export interface Capacity {
  grid: number
  data_cells: number
  raw_bytes: number
  post_ecc_bytes: number
  metadata_bytes: number
  droplet_bytes: number
}

export interface StreamInfo {
  id: string
  filename: string
  mime_type: string
  file_size: number
  sha256: string
  block_size: number
  source_blocks: number
  cycle_frames: number
  profile: Profile
  capacity: Capacity
}

export interface DecodeInfo {
  ok: boolean
  stream_id: string
  droplet_id: number
  degree: number
  version: number
  ecc: ECC
  mask: number
  rs_corrected_symbols: number
  confidence: number
  calibration_rmse: number
  geometry: string
  filename: string
  mime_type: string
  file_size: number
  source_blocks: number
  block_size: number
}

export interface ReceiverStatus {
  id: string
  stream_id: string | null
  filename: string | null
  mime_type: string | null
  file_size: number | null
  source_blocks: number
  recovered_blocks: number
  progress: number
  frames_seen: number
  frames_decoded: number
  bad_frames: number
  duplicates: number
  repair_equations: number
  complete: boolean
  verified: boolean
  last_error: string | null
  model_id: string | null
}

export type ModelArchitecture = 'mlp' | 'residual_ffn' | 'mha_transformer' | 'mla_transformer'
export type Activation = 'relu' | 'gelu' | 'silu'

export interface ModelInfo {
  id: string
  name: string
  palette_signature: string
  palette: string[]
  architecture: ModelArchitecture
  architecture_label: string
  depth: number
  width: number
  ffn_ratio: number
  attention_heads: number
  latent_dim: number
  activation: Activation
  spatial_radius: number
  context_side: number
  input_dim: number
  psf_sigma: number
  parameters: number
  samples: number
  epochs: number
  batch_size: number
  effective_batch_size?: number
  learning_rate: number
  weight_decay: number
  train_accuracy: number
  test_accuracy: number
  history: HistoryPoint[]
  created_at: number
}

export interface HistoryPoint {
  epoch: number
  loss: number
  train_accuracy: number
  test_accuracy: number
}

export interface TrainJob {
  id: string
  state: string
  progress: number
  epoch: number
  epochs: number
  architecture?: ModelArchitecture
  history: HistoryPoint[]
  error: string | null
  model_id: string | null
}
