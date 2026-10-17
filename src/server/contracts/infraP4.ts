/**
 * SigForge Canonical Contracts - P4 AI & Compute Infrastructure Specification
 * Implements Stage 4:
 * - Versioned model weights and experiment artifact storage with SHA-256 verification
 * - Unified Model Lifecycle Engine interface (Train, Infer, Evaluate)
 * - Background Worker Pool with task queuing and resource isolation
 */

export type ModelFramework = 'ONNX' | 'LIGHTGBM' | 'PYTORCH_TORCHSCRIPT' | 'TENSORFLOW_LITE';

export interface ModelArtifactManifest {
  artifact_id: string;
  model_name: string;
  version: string; // Semantic versioning, e.g. 'v1.2.0'
  framework: ModelFramework;
  weights_sha256: string;
  weights_size_bytes: number;
  hyperparameters: Record<string, string | number | boolean>;
  training_dataset_fingerprint: string;
  feature_schema: string[];
  created_at_utc: string;
  storage_path: string;
  is_verified: boolean;
}

export interface TrainingParams {
  model_name: string;
  framework: ModelFramework;
  dataset_fingerprint: string;
  hyperparameters: Record<string, string | number | boolean>;
  feature_names: string[];
}

export interface TrainingJobResult {
  artifact_manifest: ModelArtifactManifest;
  epochs_completed: number;
  final_training_loss: number;
  validation_ic: number;
  duration_ms: number;
  trained_at_utc: string;
}

export interface InferenceJobResult {
  artifact_id: string;
  input_samples_count: number;
  predictions: number[]; // Directional forecast or return expectation in bps
  confidence_scores: number[];
  latency_microseconds: number;
  inferred_at_utc: string;
}

export interface EvaluationJobResult {
  artifact_id: string;
  oos_dataset_fingerprint: string;
  sample_count: number;
  metrics: {
    information_coefficient: number;
    rank_ic: number;
    annualized_sharpe: number;
    max_drawdown_pct: number;
    net_edge_bps: number;
    meets_production_gate: boolean;
  };
  duration_ms: number;
  evaluated_at_utc: string;
}

export type TaskType = 'TRAIN' | 'INFER' | 'EVALUATE';
export type TaskPriority = 'CRITICAL_INFERENCE' | 'HIGH_EVALUATION' | 'BACKGROUND_TRAINING';
export type TaskStatus = 'QUEUED' | 'RUNNING' | 'COMPLETED' | 'FAILED';

export interface WorkerTask {
  task_id: string;
  task_type: TaskType;
  priority: TaskPriority;
  status: TaskStatus;
  created_at_utc: string;
  started_at_utc?: string;
  completed_at_utc?: string;
  allocated_memory_mb: number;
  payload: Record<string, any>;
  result?: any;
  error?: string;
}

export interface WorkerPoolStatus {
  total_workers: number;
  active_workers: number;
  idle_workers: number;
  queued_tasks_count: number;
  completed_tasks_count: number;
  max_training_concurrency: number;
  active_training_jobs: number;
  average_inference_latency_us: number;
  memory_allocated_mb: number;
}
