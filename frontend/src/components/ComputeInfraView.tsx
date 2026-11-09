/**
 * SigForge Compute Infrastructure & Worker Pool Component
 * Covers:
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
} from '../server/contracts/computeInfra';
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
import { useI18n } from '../i18n';

export const ComputeInfraView: React.FC = () => {
  const { t } = useI18n();
  const [artifacts, setArtifacts] = useState<ModelArtifactManifest[]>([]);
  const [poolStatus, setPoolStatus] = useState<WorkerPoolStatus | null>(null);
  const [tasks, setTasks] = useState<WorkerTask[]>([]);
  const [loading, setLoading] = useState<boolean>(true);

  // Unified execution form state
  const [selectedArtifactId, setSelectedArtifactId] = useState<string>('');  // the first real artifact is chosen once loaded; never a preset id
  const [taskType, setTaskType] = useState<'INFER' | 'EVALUATE' | 'TRAIN'>('INFER');
  const [taskPriority, setTaskPriority] = useState<'CRITICAL_INFERENCE' | 'HIGH_EVALUATION' | 'BACKGROUND_TRAINING'>('CRITICAL_INFERENCE');
  const [executing, setExecuting] = useState<boolean>(false);
  const [lastResult, setLastResult] = useState<any>(null);

  const fetchInfraData = async () => {
    setLoading(true);
    try {
      const [artRes, poolRes, tasksRes] = await Promise.all([
        apiFetch('/api/infra/artifacts'),
        apiFetch('/api/infra/workers/status'),
        apiFetch('/api/infra/jobs'),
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
        const tj = await tasksRes.json();
        setTasks(tj.tasks || []);
      }
    } catch (err) {
      console.error('Failed to load compute infra data:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchInfraData();
  }, []);

  const handleDispatchTask = async (e: React.FormEvent) => {
    e.preventDefault();
    setExecuting(true);
    setLastResult(null);

    try {
      if (taskType === 'INFER') {
        // Fast-path synchronous inference test
        const res = await apiFetch('/api/infra/unified/infer', {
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
        const res = await apiFetch('/api/infra/unified/evaluate', {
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
        const res = await apiFetch('/api/infra/jobs/submit', {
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
      {/* Top banner: compute infrastructure */}
      <div className="bg-surface border border-slate-800 rounded-xl p-5 shadow-xl">
        <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-slate-800">
          <div className="flex items-center space-x-3">
            <div className="p-2.5 rounded-lg bg-cyan-950/80 border border-cyan-800 text-cyan-400">
              <Server className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center space-x-2">
                <h2 className="text-base font-extrabold text-slate-100">
                  {t('compute.title')}
                </h2>
                <span className="px-2 py-0.5 rounded text-[11px] font-mono font-bold bg-cyan-950 text-cyan-400 border border-cyan-800">
                  {t('compute.badge')}
                </span>
              </div>
              <p className="text-xs text-slate-400 mt-0.5">
                {t('compute.subtitle')}
              </p>
            </div>
          </div>

          <button
            onClick={fetchInfraData}
            disabled={loading}
            className="flex items-center space-x-1 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-mono text-slate-300 border border-slate-700 transition-all"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin text-cyan-400' : ''}`} />
            <span>{t('compute.refresh')}</span>
          </button>
        </div>

        {/* Worker Pool HUD Metrics */}
        <div className="grid grid-cols-2 md:grid-cols-5 gap-3 pt-4 text-xs font-mono">
          <div className="p-3 bg-inset border border-slate-800/80 rounded-lg">
            <div className="text-[11px] text-slate-400">{t('compute.pool.title')}</div>
            <div className={`text-base font-black mt-0.5 ${poolStatus ? 'text-slate-200' : 'text-slate-500'}`}>
              {t('compute.pool.busy', { active: poolStatus?.active_workers ?? '--', total: poolStatus?.total_workers ?? '--' })}
            </div>
            <div className="text-[11px] text-slate-400 mt-1">
              {t('compute.pool.idle', { n: poolStatus?.idle_workers ?? '--' })}
            </div>
          </div>

          <div className="p-3 bg-inset border border-slate-800/80 rounded-lg">
            <div className="text-[11px] text-slate-400">{t('compute.pool.isolation')}</div>
            <div className={`text-base font-black mt-0.5 ${poolStatus ? 'text-slate-200' : 'text-slate-500'}`}>
              {t('compute.pool.maxTrain', { active: poolStatus?.active_training_jobs ?? '--', max: poolStatus?.max_training_concurrency ?? '--' })}
            </div>
            <div className="text-[11px] text-slate-400 mt-1">
              {t('compute.pool.headroom')}
            </div>
          </div>

          <div className="p-3 bg-inset border border-slate-800/80 rounded-lg">
            <div className="text-[11px] text-slate-400">{t('compute.pool.latency')}</div>
            <div className={`text-base font-black mt-0.5 flex items-center space-x-1 ${poolStatus?.average_inference_latency_us != null ? 'text-slate-200' : 'text-slate-500'}`}>
              <Zap className="w-3.5 h-3.5" />
              <span>{poolStatus?.average_inference_latency_us != null ? `${poolStatus.average_inference_latency_us} μs` : '--'}</span>
            </div>
            <div className="text-[11px] text-slate-400 mt-1">
              {t('compute.pool.subMs')}
            </div>
          </div>

          <div className="p-3 bg-inset border border-slate-800/80 rounded-lg">
            <div className="text-[11px] text-slate-400">{t('compute.pool.memory')}</div>
            <div className={`text-base font-black mt-0.5 ${poolStatus?.memory_allocated_mb != null ? 'text-slate-200' : 'text-slate-500'}`}>
              {poolStatus?.memory_allocated_mb != null ? `${poolStatus.memory_allocated_mb} MB` : '--'}
            </div>
            <div className="text-[11px] text-slate-400 mt-1">
              {t('compute.pool.quota')}
            </div>
          </div>

          <div className="p-3 bg-inset border border-slate-800/80 rounded-lg">
            <div className="text-[11px] text-slate-400">{t('compute.pool.queue')}</div>
            <div className="text-base font-black text-slate-200 mt-0.5">
              {t('compute.pool.queued', { n: poolStatus?.queued_tasks_count ?? '--' })}
            </div>
            <div className="text-[11px] text-slate-400 mt-1">
              {t('compute.pool.completed', { n: poolStatus?.completed_tasks_count ?? '--' })}
            </div>
          </div>
        </div>
      </div>

      {/* Grid: 2 Columns */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Column 1: Model Artifacts Vault & Cryptographic Hashes */}
        <div className="bg-surface border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
          <div className="flex items-center justify-between pb-3 border-b border-slate-800">
            <div className="flex items-center space-x-2">
              <HardDrive className="w-4 h-4 text-cyan-400" />
              <h3 className="font-extrabold text-sm text-slate-100">
                {t('compute.vault.title')}
              </h3>
            </div>
            <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-cyan-950 text-cyan-400 border border-cyan-800">
              {t('compute.vault.badge')}
            </span>
          </div>

          <p className="text-xs text-slate-400">
            {t('compute.vault.desc')}
          </p>

          <div className="space-y-3">
            {!artifacts.length && <div className="py-6 text-center text-xs text-slate-400">{t('compute.vault.empty')}</div>}
            {artifacts.map(art => {
              return (
                <div
                  key={art.artifact_id}
                  className="p-3.5 bg-slate-950/60 border border-slate-800 rounded-lg text-xs font-mono space-y-2.5"
                >
                  <div className="flex items-center justify-between pb-2 border-b border-slate-800/60">
                    <div className="flex items-center space-x-2">
                      <span className="font-bold text-slate-100 text-sm">{art.model_name}</span>
                      <span className="text-[11px] px-1.5 py-0.5 rounded bg-slate-900 border border-slate-700 text-cyan-400">
                        {art.version}
                      </span>
                      <span className="text-[11px] px-1.5 py-0.5 rounded-md bg-slate-900 text-slate-300 border border-slate-800 font-bold">
                        {art.framework}
                      </span>
                    </div>

                    <button
                      disabled
                      title={t('compute.vault.verifyUnwired')}
                      className="px-2.5 py-1 rounded bg-slate-800 text-slate-500 border border-slate-700 text-[11px] flex items-center space-x-1 cursor-not-allowed"
                    >
                      <ShieldCheck className="w-3 h-3 text-slate-500" />
                      <span>{t('compute.vault.verifyUnwired')}</span>
                    </button>
                  </div>

                  <div className="text-[11px] text-slate-300">
                    <span className="text-slate-500">{t('compute.vault.storage')}</span>
                    <span className="text-slate-300">{art.storage_path}</span>
                    <span className="text-slate-500 ml-2">{t('compute.vault.bytes', { n: art.weights_size_bytes })}</span>
                  </div>

                  <div className="p-2 bg-slate-900 rounded border border-slate-800 text-[11px] break-all">
                    <span className="text-slate-400 font-bold">{t('compute.vault.digest')}</span>
                    <span className="text-cyan-300">{art.weights_sha256}</span>
                  </div>

                  <div className="text-[11px] text-slate-400">
                    {t('compute.vault.features', { n: art.feature_schema.length, list: art.feature_schema.join(', ') })}
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Column 2: Unified Engine Execution & Worker Task Dispatcher */}
        <div className="bg-surface border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
          <div className="flex items-center justify-between pb-3 border-b border-slate-800">
            <div className="flex items-center space-x-2">
              <Cpu className="w-4 h-4 text-slate-400" />
              <h3 className="font-extrabold text-sm text-slate-100">
                {t('compute.engine.title')}
              </h3>
            </div>
            <span className="text-[11px] px-2 py-0.5 rounded-md bg-slate-900 text-slate-400 border border-slate-800">
              {t('compute.engine.badge')}
            </span>
          </div>

          <p className="text-xs text-slate-400">
            {t('compute.engine.desc')}
          </p>

          <form onSubmit={handleDispatchTask} className="p-3.5 bg-slate-900/80 border border-slate-800 rounded-lg text-xs space-y-3 font-mono">
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-[11px] text-slate-400 block mb-1">{t('compute.engine.artifact')}</label>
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
                <label className="text-[11px] text-slate-400 block mb-1">{t('compute.engine.operation')}</label>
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
                  <option value="INFER">{t('compute.engine.optInfer')}</option>
                  <option value="EVALUATE">{t('compute.engine.optEvaluate')}</option>
                  <option value="TRAIN">{t('compute.engine.optTrain')}</option>
                </select>
              </div>
            </div>

            <div>
              <label className="text-[11px] text-slate-400 block mb-1">{t('compute.engine.priority')}</label>
              <select
                value={taskPriority}
                onChange={e => setTaskPriority(e.target.value as any)}
                className="w-full bg-slate-950 border border-slate-800 rounded px-2 py-1 text-slate-200 text-xs"
              >
                <option value="CRITICAL_INFERENCE">{t('compute.engine.optCritical')}</option>
                <option value="HIGH_EVALUATION">{t('compute.engine.optHigh')}</option>
                <option value="BACKGROUND_TRAINING">{t('compute.engine.optBackground')}</option>
              </select>
            </div>

            <button
              type="submit"
              disabled={executing || !selectedArtifactId}
              className="w-full py-2 rounded-md bg-cyan-600 hover:bg-cyan-500 disabled:bg-slate-800 disabled:text-slate-500 disabled:cursor-not-allowed text-slate-950 font-bold text-xs transition-all flex items-center justify-center space-x-1.5 shadow-md"
            >
              <Play className="w-3.5 h-3.5" />
              <span>{executing ? t('compute.engine.executing') : t('compute.engine.dispatch', { type: taskType })}</span>
            </button>
          </form>

          {/* Execution Result Display */}
          {lastResult && (
            <div className="p-3 bg-slate-950 border border-slate-800 rounded-lg text-xs font-mono space-y-2">
              <div className="flex items-center justify-between pb-1 border-b border-slate-800">
                <span className="font-bold text-slate-200">{t('compute.engine.result', { type: lastResult.type })}</span>
                <span className="text-[11px] text-emerald-400">{t('compute.engine.completed')}</span>
              </div>

              {lastResult.type === 'INFER' && (
                <div className="space-y-1.5 text-[11px]">
                  <div>
                    <span className="text-slate-400">{t('compute.engine.latency')}</span>
                    <span className="text-cyan-400 font-bold">{lastResult.data.latency_microseconds} μs</span>
                  </div>
                  <div>
                    <span className="text-slate-400">{t('compute.engine.predictions')}</span>
                    <span className="text-emerald-400 font-bold">{JSON.stringify(lastResult.data.predictions)}</span>
                  </div>
                  <div>
                    <span className="text-slate-400">{t('compute.engine.confidence')}</span>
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
                    <span className="text-slate-400">{t('compute.engine.netEdge')}</span>
                    <span className="text-emerald-400 font-bold">{lastResult.data.metrics.net_edge_bps} bps</span>
                  </div>
                  <div>
                    <span className="text-slate-400">{t('compute.engine.sharpe')}</span>
                    <span className="text-slate-200 font-bold">{lastResult.data.metrics.annualized_sharpe}</span>
                  </div>
                  <div>
                    <span className="text-slate-400">{t('compute.engine.gate')}</span>
                    <span className={`font-bold ${lastResult.data.metrics.meets_production_gate ? 'text-emerald-400' : 'text-rose-400'}`}>
                      {lastResult.data.metrics.meets_production_gate ? t('compute.engine.passed') : t('compute.engine.rejected')}
                    </span>
                  </div>
                </div>
              )}

              {lastResult.type === 'QUEUED_TASK' && (
                <div className="text-[11px] text-slate-300">
                  {t('compute.engine.taskAccepted', { id: lastResult.data.task_id, status: lastResult.data.status })}
                </div>
              )}
            </div>
          )}

          {/* Recent Worker Tasks */}
          <div className="space-y-2">
            <div className="text-xs font-bold text-slate-300">{t('compute.engine.recent', { n: tasks.length })}</div>
            <div className="max-h-48 overflow-y-auto space-y-1.5 text-[11px] font-mono">
              {tasks.length === 0 ? (
                <div className="text-slate-500 py-2">{t('compute.engine.noTasks')}</div>
              ) : (
                tasks.slice(-4).reverse().map(tk => (
                  <div key={tk.task_id} className="p-2 rounded bg-slate-950/70 border border-slate-800 flex items-center justify-between">
                    <div>
                      <span className="font-bold text-slate-200">{tk.task_type}</span>
                      <span className="text-[11px] text-slate-500 ml-1.5">[{tk.priority}]</span>
                    </div>
                    <div className="flex items-center space-x-2">
                      <span className="text-[11px] text-slate-400">{tk.allocated_memory_mb} MB</span>
                      <span
                        className={`px-1.5 py-0.2 rounded text-[11px] font-bold ${
                          tk.status === 'COMPLETED'
                            ? 'bg-emerald-950 text-emerald-400 border border-emerald-800'
                            : tk.status === 'RUNNING'
                            ? 'bg-cyan-950 text-cyan-400 border border-cyan-800 animate-pulse'
                            : 'bg-amber-950 text-amber-400 border border-amber-800'
                        }`}
                      >
                        {tk.status}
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
