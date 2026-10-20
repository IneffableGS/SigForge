/**
 * SigForge Compute Infrastructure & Worker Pool Component (P4)
 * Implements Stage 4:
 * - Versioned model weights and experiment artifact vault with SHA-256 integrity verification
 * - Unified Model Lifecycle Engine (Train, Infer, Evaluate) with microsecond quant telemetry
 * - Background Worker Pool with priority queue preemption and strict resource isolation
 */

import React, { useState, useEffect } from 'react';
import {
  ModelArtifactManifest,
  WorkerPoolStatus,
  WorkerTask,
  InferenceJobResult,
  EvaluationJobResult,
} from '../server/contracts/infraP4';
import {
  Cpu,
  Database,
  Layers,
  Play,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Zap,
  Server,
  ArrowRight,
  Clock,
  Activity,
  HardDrive,
  CheckCircle2,
} from 'lucide-react';
import { apiFetch } from '../utils/api';

export const ComputeInfraP4View: React.FC = () => {
  const [artifacts, setArtifacts] = useState<ModelArtifactManifest[]>([]);
  const [poolStatus, setPoolStatus] = useState<WorkerPoolStatus | null>(null);
  const [tasks, setTasks] = useState<WorkerTask[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [verifyingId, setVerifyingId] = useState<string | null>(null);
  const [verifyResults, setVerifyResults] = useState<Record<string, { valid: boolean; hash: string }>>({});

  // Unified execution form state
  const [selectedArtifactId, setSelectedArtifactId] = useState<string>('ART-ONNX-FUNDING-V1');
  const [taskType, setTaskType] = useState<'INFER' | 'EVALUATE' | 'TRAIN'>('INFER');
  const [taskPriority, setTaskPriority] = useState<'CRITICAL_INFERENCE' | 'HIGH_EVALUATION' | 'BACKGROUND_TRAINING'>('CRITICAL_INFERENCE');
  const [executing, setExecuting] = useState<boolean>(false);
  const [lastResult, setLastResult] = useState<any>(null);

  const fetchInfraData = async () => {
    setLoading(true);
    try {
      const [artRes, poolRes, tasksRes] = await Promise.all([
        apiFetch('/api/infra/p4/artifacts'),
        apiFetch('/api/infra/p4/workers/status'),
        apiFetch('/api/infra/p4/jobs'),
      ]);

      if (artRes.ok) {
        const d = await artRes.json();
        setArtifacts(d.artifacts || []);
        if (d.artifacts?.length > 0 && !selectedArtifactId) {
          setSelectedArtifactId(d.artifacts[0].artifact_id);
        }
      }
      if (poolRes.ok) {
        const p = await poolRes.json();
        setPoolStatus(p.status || null);
      }
      if (tasksRes.ok) {
        const t = await tasksRes.json();
        setTasks(t.tasks || []);
      }
    } catch (err) {
      console.error('Failed to load P4 compute infra data:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchInfraData();
  }, []);

  const handleVerifyArtifact = async (artifactId: string) => {
    setVerifyingId(artifactId);
    try {
      const res = await apiFetch(`/api/infra/p4/artifacts/${artifactId}/verify`);
      if (res.ok) {
        const data = await res.json();
        setVerifyResults(prev => ({
          ...prev,
          [artifactId]: {
            valid: data.verification.valid,
            hash: data.verification.computed_sha256,
          },
        }));
      }
    } catch (err) {
      console.error('Artifact verification error:', err);
    } finally {
      setVerifyingId(null);
    }
  };

  const handleDispatchTask = async (e: React.FormEvent) => {
    e.preventDefault();
    setExecuting(true);
    setLastResult(null);

    try {
      if (taskType === 'INFER') {
        // Fast-path synchronous inference test
        const res = await apiFetch('/api/infra/p4/unified/infer', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            artifact_id: selectedArtifactId,
            features: [
              [0.45, 0.22, 1.15, -0.08, 0.35],
              [-0.12, 0.65, 0.45, 0.32, -0.15],
            ],
          }),
        });
        const data = await res.json();
        setLastResult({ type: 'INFER', data: data.result });
      } else if (taskType === 'EVALUATE') {
        const res = await apiFetch('/api/infra/p4/unified/evaluate', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            artifact_id: selectedArtifactId,
            oos_dataset_fingerprint: 'oos-eval-2026-q3-purged',
          }),
        });
        const data = await res.json();
        setLastResult({ type: 'EVALUATE', data: data.result });
      } else {
        // Submit background worker task
        const res = await apiFetch('/api/infra/p4/jobs/submit', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            task_type: taskType,
            priority: taskPriority,
            payload: {
              model_name: 'DynamicCarryModel',
              framework: 'ONNX',
              dataset_fingerprint: 'ds-funding-solusdt-1h',
            },
          }),
        });
        const data = await res.json();
        setLastResult({ type: 'QUEUED_TASK', data: data.task });
      }

      await fetchInfraData();
    } catch (err) {
      console.error('Task execution failed:', err);
    } finally {
      setExecuting(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Top Banner: Stage 4 Compute Infrastructure */}
      <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl">
        <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-slate-800">
          <div className="flex items-center space-x-3">
            <div className="p-2.5 rounded-lg bg-cyan-950/80 border border-cyan-800 text-cyan-400">
              <Server className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center space-x-2">
                <h2 className="text-base font-extrabold text-slate-100 uppercase tracking-wide">
                  Stage 4 (P4): AI & Compute Infrastructure
                </h2>
                <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-cyan-950 text-cyan-400 border border-cyan-800">
                  RESOURCE ISOLATION & ARTIFACT VAULT
                </span>
              </div>
              <p className="text-xs text-slate-400 mt-0.5">
                Versioned Weights • SHA-256 Storage • Unified Engine (Train/Infer/Eval) • Worker Priority Queue
              </p>
            </div>
          </div>

          <button
            onClick={fetchInfraData}
            disabled={loading}
            className="flex items-center space-x-1 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-mono text-slate-300 border border-slate-700 transition-all"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin text-cyan-400' : ''}`} />
            <span>Refresh Infra</span>
          </button>
        </div>

        {/* Worker Pool HUD Metrics */}
        <div className="grid grid-cols-2 md:grid-cols-5 gap-3 pt-4 text-xs font-mono">
          <div className="p-3 bg-[#0a0f1d] border border-slate-800/80 rounded-lg">
            <div className="text-[10px] text-slate-400 uppercase">Worker Pool</div>
            <div className="text-base font-black text-cyan-400 mt-0.5">
              {poolStatus?.active_workers ?? '--'} / {poolStatus?.total_workers ?? '--'} Busy
            </div>
            <div className="text-[11px] text-slate-400 mt-1">
              {poolStatus?.idle_workers ?? '--'} idle slots
            </div>
          </div>

          <div className="p-3 bg-[#0a0f1d] border border-slate-800/80 rounded-lg">
            <div className="text-[10px] text-slate-400 uppercase">Resource Isolation</div>
            <div className="text-base font-black text-emerald-400 mt-0.5">
              {poolStatus?.active_training_jobs ?? '--'} / {poolStatus?.max_training_concurrency ?? '--'} Max Train
            </div>
            <div className="text-[11px] text-slate-400 mt-1">
              Guarantees event loop headroom
            </div>
          </div>

          <div className="p-3 bg-[#0a0f1d] border border-slate-800/80 rounded-lg">
            <div className="text-[10px] text-slate-400 uppercase">Inference Latency</div>
            <div className="text-base font-black text-indigo-400 mt-0.5 flex items-center space-x-1">
              <Zap className="w-3.5 h-3.5" />
              <span>{poolStatus?.average_inference_latency_us ?? '--'} μs</span>
            </div>
            <div className="text-[11px] text-slate-400 mt-1">
              Sub-millisecond quant execution
            </div>
          </div>

          <div className="p-3 bg-[#0a0f1d] border border-slate-800/80 rounded-lg">
            <div className="text-[10px] text-slate-400 uppercase">Memory Allocation</div>
            <div className="text-base font-black text-amber-400 mt-0.5">
              {poolStatus?.memory_allocated_mb ?? '--'} MB
            </div>
            <div className="text-[11px] text-slate-400 mt-1">
              Virtual worker heap quota
            </div>
          </div>

          <div className="p-3 bg-[#0a0f1d] border border-slate-800/80 rounded-lg">
            <div className="text-[10px] text-slate-400 uppercase">Task Queue Depth</div>
            <div className="text-base font-black text-slate-200 mt-0.5">
              {poolStatus?.queued_tasks_count ?? '--'} Queued
            </div>
            <div className="text-[11px] text-slate-400 mt-1">
              {poolStatus?.completed_tasks_count ?? '--'} completed
            </div>
          </div>
        </div>
      </div>

      {/* Grid: 2 Columns */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Column 1: Model Artifacts Vault & Cryptographic Hashes */}
        <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
          <div className="flex items-center justify-between pb-3 border-b border-slate-800">
            <div className="flex items-center space-x-2">
              <HardDrive className="w-4 h-4 text-cyan-400" />
              <h3 className="font-extrabold text-sm text-slate-100">
                Model Weights &amp; Artifact Storage Vault
              </h3>
            </div>
            <span className="text-[10px] font-mono uppercase px-2 py-0.5 rounded bg-cyan-950 text-cyan-400 border border-cyan-800">
              SHA-256 Immutability
            </span>
          </div>

          <p className="text-xs text-slate-400">
            Cryptographically sealed model weights and hyperparameter manifests. Byte-level alterations invalidate the artifact and abort inference fail-closed.
          </p>

          <div className="space-y-3">
            {artifacts.map(art => {
              const verify = verifyResults[art.artifact_id];

              return (
                <div
                  key={art.artifact_id}
                  className="p-3.5 bg-slate-950/60 border border-slate-800 rounded-lg text-xs font-mono space-y-2.5"
                >
                  <div className="flex items-center justify-between pb-2 border-b border-slate-800/60">
                    <div className="flex items-center space-x-2">
                      <span className="font-bold text-slate-100 text-sm">{art.model_name}</span>
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-900 border border-slate-700 text-cyan-400">
                        {art.version}
                      </span>
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-indigo-950 text-indigo-300 border border-indigo-800 font-bold">
                        {art.framework}
                      </span>
                    </div>

                    <button
                      onClick={() => handleVerifyArtifact(art.artifact_id)}
                      disabled={verifyingId === art.artifact_id}
                      className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 text-[10px] flex items-center space-x-1"
                    >
                      <ShieldCheck className={`w-3 h-3 ${verifyingId === art.artifact_id ? 'animate-spin text-cyan-400' : 'text-emerald-400'}`} />
                      <span>{verifyingId === art.artifact_id ? 'Checking...' : 'Verify Hash'}</span>
                    </button>
                  </div>

                  <div className="text-[11px] text-slate-300">
                    <span className="text-slate-500">Storage URI: </span>
                    <span className="text-slate-300">{art.storage_path}</span>
                    <span className="text-slate-500 ml-2">({art.weights_size_bytes} bytes)</span>
                  </div>

                  <div className="p-2 bg-slate-900 rounded border border-slate-800 text-[10px] break-all">
                    <span className="text-slate-400 font-bold">SHA-256 Digest: </span>
                    <span className="text-cyan-300">{art.weights_sha256}</span>
                  </div>

                  <div className="text-[10px] text-slate-400">
                    Features ({art.feature_schema.length}): {art.feature_schema.join(', ')}
                  </div>

                  {verify && (
                    <div
                      className={`p-2 rounded text-[11px] flex items-center space-x-1.5 ${
                        verify.valid
                          ? 'bg-emerald-950/50 border border-emerald-800 text-emerald-300'
                          : 'bg-rose-950/50 border border-rose-800 text-rose-300'
                      }`}
                    >
                      {verify.valid ? (
                        <>
                          <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 flex-shrink-0" />
                          <span>Cryptographic SHA-256 integrity VERIFIED intact. No weight tampering detected.</span>
                        </>
                      ) : (
                        <>
                          <ShieldAlert className="w-3.5 h-3.5 text-rose-400 flex-shrink-0" />
                          <span>Integrity Check FAILED: Weights payload mismatch!</span>
                        </>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>

        {/* Column 2: Unified Engine Execution & Worker Task Dispatcher */}
        <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
          <div className="flex items-center justify-between pb-3 border-b border-slate-800">
            <div className="flex items-center space-x-2">
              <Cpu className="w-4 h-4 text-indigo-400" />
              <h3 className="font-extrabold text-sm text-slate-100">
                Unified Lifecycle Engine &amp; Worker Dispatcher
              </h3>
            </div>
            <span className="text-[10px] font-mono uppercase px-2 py-0.5 rounded bg-indigo-950 text-indigo-400 border border-indigo-800">
              Train • Infer • Eval
            </span>
          </div>

          <p className="text-xs text-slate-400">
            Execute high-frequency inference, out-of-sample benchmark evaluation, or dispatch background training tasks with priority scheduling.
          </p>

          <form onSubmit={handleDispatchTask} className="p-3.5 bg-slate-900/80 border border-slate-800 rounded-lg text-xs space-y-3 font-mono">
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-[10px] text-slate-400 block mb-1">Target Artifact</label>
                <select
                  value={selectedArtifactId}
                  onChange={e => setSelectedArtifactId(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-800 rounded px-2 py-1 text-slate-200 text-xs"
                >
                  {artifacts.map(a => (
                    <option key={a.artifact_id} value={a.artifact_id}>
                      {a.model_name} ({a.version})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="text-[10px] text-slate-400 block mb-1">Operation Type</label>
                <select
                  value={taskType}
                  onChange={e => {
                    const val = e.target.value as any;
                    setTaskType(val);
                    if (val === 'INFER') setTaskPriority('CRITICAL_INFERENCE');
                    else if (val === 'EVALUATE') setTaskPriority('HIGH_EVALUATION');
                    else setTaskPriority('BACKGROUND_TRAINING');
                  }}
                  className="w-full bg-slate-950 border border-slate-800 rounded px-2 py-1 text-slate-200 text-xs"
                >
                  <option value="INFER">INFER (Synchronous Microsecond)</option>
                  <option value="EVALUATE">EVALUATE (OOS 22.0 bps Gate)</option>
                  <option value="TRAIN">TRAIN (Background Isolated Worker)</option>
                </select>
              </div>
            </div>

            <div>
              <label className="text-[10px] text-slate-400 block mb-1">Queue Priority</label>
              <select
                value={taskPriority}
                onChange={e => setTaskPriority(e.target.value as any)}
                className="w-full bg-slate-950 border border-slate-800 rounded px-2 py-1 text-slate-200 text-xs"
              >
                <option value="CRITICAL_INFERENCE">CRITICAL_INFERENCE (Preemptive)</option>
                <option value="HIGH_EVALUATION">HIGH_EVALUATION (Benchmarking)</option>
                <option value="BACKGROUND_TRAINING">BACKGROUND_TRAINING (Isolated)</option>
              </select>
            </div>

            <button
              type="submit"
              disabled={executing}
              className="w-full py-2 rounded bg-indigo-600 hover:bg-indigo-500 text-white font-bold text-xs transition-all flex items-center justify-center space-x-1.5 shadow-md shadow-indigo-600/20"
            >
              <Play className="w-3.5 h-3.5" />
              <span>{executing ? 'Executing on Compute Engine...' : `Dispatch ${taskType} Job`}</span>
            </button>
          </form>

          {/* Execution Result Display */}
          {lastResult && (
            <div className="p-3 bg-slate-950 border border-slate-800 rounded-lg text-xs font-mono space-y-2">
              <div className="flex items-center justify-between pb-1 border-b border-slate-800">
                <span className="font-bold text-slate-200">Execution Result ({lastResult.type})</span>
                <span className="text-[10px] text-emerald-400">COMPLETED</span>
              </div>

              {lastResult.type === 'INFER' && (
                <div className="space-y-1.5 text-[11px]">
                  <div>
                    <span className="text-slate-400">Latency: </span>
                    <span className="text-cyan-400 font-bold">{lastResult.data.latency_microseconds} μs</span>
                  </div>
                  <div>
                    <span className="text-slate-400">Predictions (bps): </span>
                    <span className="text-emerald-400 font-bold">{JSON.stringify(lastResult.data.predictions)}</span>
                  </div>
                  <div>
                    <span className="text-slate-400">Confidence Scores: </span>
                    <span className="text-indigo-400">{JSON.stringify(lastResult.data.confidence_scores)}</span>
                  </div>
                </div>
              )}

              {lastResult.type === 'EVALUATE' && (
                <div className="grid grid-cols-2 gap-2 text-[11px]">
                  <div>
                    <span className="text-slate-400">IC: </span>
                    <span className="text-cyan-400 font-bold">{lastResult.data.metrics.information_coefficient}</span>
                  </div>
                  <div>
                    <span className="text-slate-400">Net Edge: </span>
                    <span className="text-emerald-400 font-bold">{lastResult.data.metrics.net_edge_bps} bps</span>
                  </div>
                  <div>
                    <span className="text-slate-400">Annualized Sharpe: </span>
                    <span className="text-slate-200 font-bold">{lastResult.data.metrics.annualized_sharpe}</span>
                  </div>
                  <div>
                    <span className="text-slate-400">22.0 bps Gate: </span>
                    <span className={`font-bold ${lastResult.data.metrics.meets_production_gate ? 'text-emerald-400' : 'text-rose-400'}`}>
                      {lastResult.data.metrics.meets_production_gate ? 'PASSED' : 'REJECTED'}
                    </span>
                  </div>
                </div>
              )}

              {lastResult.type === 'QUEUED_TASK' && (
                <div className="text-[11px] text-slate-300">
                  Task <span className="text-cyan-400 font-bold">{lastResult.data.task_id}</span> accepted into worker queue with status <span className="text-amber-400">{lastResult.data.status}</span>.
                </div>
              )}
            </div>
          )}

          {/* Recent Worker Tasks */}
          <div className="space-y-2">
            <div className="text-xs font-bold text-slate-300">Recent Worker Tasks ({tasks.length})</div>
            <div className="max-h-48 overflow-y-auto space-y-1.5 text-[11px] font-mono">
              {tasks.length === 0 ? (
                <div className="text-slate-500 py-2">No background worker tasks executed yet.</div>
              ) : (
                tasks.slice(-4).reverse().map(t => (
                  <div key={t.task_id} className="p-2 rounded bg-slate-950/70 border border-slate-800 flex items-center justify-between">
                    <div>
                      <span className="font-bold text-slate-200">{t.task_type}</span>
                      <span className="text-[10px] text-slate-500 ml-1.5">[{t.priority}]</span>
                    </div>
                    <div className="flex items-center space-x-2">
                      <span className="text-[10px] text-slate-400">{t.allocated_memory_mb} MB</span>
                      <span
                        className={`px-1.5 py-0.2 rounded text-[10px] font-bold ${
                          t.status === 'COMPLETED'
                            ? 'bg-emerald-950 text-emerald-400 border border-emerald-800'
                            : t.status === 'RUNNING'
                            ? 'bg-cyan-950 text-cyan-400 border border-cyan-800 animate-pulse'
                            : 'bg-amber-950 text-amber-400 border border-amber-800'
                        }`}
                      >
                        {t.status}
                      </span>
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
