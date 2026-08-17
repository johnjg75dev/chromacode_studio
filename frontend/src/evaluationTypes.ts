import type { Profile } from './types'

export interface EvaluationCondition {
  id: string
  label: string
  family: string
  severity: number
  noise?: number
  brightness?: number
  temperature?: number
  gamma?: number
  contamination?: number
  calibration_error?: number
  quantization?: number
}

export interface ClassMetric {
  class_id: number
  name: string
  support: number
  correct: number
  precision: number
  recall: number
  f1: number
  false_positives: number
  false_negatives: number
  mean_confidence: number
}

export interface CalibrationBin {
  lower: number
  upper: number
  count: number
  accuracy: number
  confidence: number
}

export interface ConditionMetrics {
  accuracy: number
  balanced_accuracy: number
  macro_precision: number
  macro_recall: number
  macro_f1: number
  top2_accuracy: number
  mean_confidence: number
  mean_margin: number
  ece: number
  log_loss: number
  brier_score: number
  latency_ms: number
  microseconds_per_sample: number
  samples_per_second: number
  confusion: number[][]
  per_class: ClassMetric[]
  calibration_bins: CalibrationBin[]
  samples: number
}

export interface EvaluationClassifier {
  id: string
  name: string
  architecture: string
  architecture_label: string
  parameters: number
  depth: number
  width: number
  attention_heads: number
  latent_dim: number
  spatial_radius: number
  context_side: number
  input_dim: number
  overall: ConditionMetrics
  reference_accuracy: number
  robustness_score: number
  worst_condition: { id: string; label: string; accuracy: number }
  worst_class: ClassMetric
  conditions: Record<string, ConditionMetrics>
}

export interface LeaderboardRow {
  id: string
  name: string
  spatial_radius: number
  overall_accuracy: number
  robustness_score: number
  macro_f1: number
  ece: number
  microseconds_per_sample: number
  worst_accuracy: number
}

export interface PairwiseResult {
  row: string
  column: string
  mean_delta: number
  wins: number
  ties: number
  losses: number
}

export interface EvaluationResult {
  evaluation_id: string
  created_at: number
  profile: Profile
  samples_per_class_per_condition: number
  total_predictions: number
  maximum_spatial_radius: number
  classes: { id: number; name: string; bits: string; color: string }[]
  conditions: EvaluationCondition[]
  classifiers: EvaluationClassifier[]
  leaderboard: LeaderboardRow[]
  pairwise: PairwiseResult[]
  best_by_condition: { condition_id: string; classifier_id: string; classifier_name: string; accuracy: number; runner_up_delta: number }[]
}

export interface EvaluationJob {
  id: string
  state: string
  progress: number
  current_classifier: string | null
  current_condition: string | null
  completed_steps: number
  total_steps: number
  error: string | null
  result: EvaluationResult | null
}
