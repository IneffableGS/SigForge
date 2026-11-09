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
import { RefreshCw } from 'lucide-react';
import { Panel } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';
import { Tag, type TagTone } from './ui/Tag';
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

  const taskTone = (status: string): TagTone =>
    status === 'COMPLETED' ? 'up' : status === 'RUNNING' ? 'tide' : 'warn';

  return (
    <div className="space-y-6">
      {/* Compute infrastructure: worker pool figures */}
      <Panel
        title={t('compute.title')}
        meta={t('compute.subtitle')}
        actions={
          <button
            onClick={fetchInfraData}
            disabled={loading}
            className="sf-btn sf-btn-secondary"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'motion-safe:animate-spin' : ''}`} />
            <span>{t('compute.refresh')}</span>
          </button>
        }
      >
        <Readout label={t('compute.title')}>
          <ReadoutItem
            lead
            label={t('compute.pool.title')}
            value={t('compute.pool.busy', { active: poolStatus?.active_workers ?? '--', total: poolStatus?.total_workers ?? '--' })}
            note={t('compute.pool.idle', { n: poolStatus?.idle_workers ?? '--' })}
            tone={poolStatus ? undefined : 'muted'}
          />
          <ReadoutItem
            label={t('compute.pool.isolation')}
            value={t('compute.pool.maxTrain', { active: poolStatus?.active_training_jobs ?? '--', max: poolStatus?.max_training_concurrency ?? '--' })}
            note={t('compute.pool.headroom')}
            tone={poolStatus ? undefined : 'muted'}
          />
          <ReadoutItem
            label={t('compute.pool.latency')}
            value={poolStatus?.average_inference_latency_us != null ? `${poolStatus.average_inference_latency_us} μs` : '--'}
            note={t('compute.pool.subMs')}
            tone={poolStatus?.average_inference_latency_us != null ? undefined : 'muted'}
          />
          <ReadoutItem
            label={t('compute.pool.memory')}
            value={poolStatus?.memory_allocated_mb != null ? `${poolStatus.memory_allocated_mb} MB` : '--'}
            note={t('compute.pool.quota')}
            tone={poolStatus?.memory_allocated_mb != null ? undefined : 'muted'}
          />
          <ReadoutItem
            label={t('compute.pool.queue')}
            value={t('compute.pool.queued', { n: poolStatus?.queued_tasks_count ?? '--' })}
            note={t('compute.pool.completed', { n: poolStatus?.completed_tasks_count ?? '--' })}
          />
        </Readout>
      </Panel>

      {/* Grid: 2 Columns */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Column 1: Model Artifacts Vault & Cryptographic Hashes */}
        <Panel title={t('compute.vault.title')} meta={t('compute.vault.desc')}>
          <div className="sf-rows">
            {!artifacts.length && <div className="sf-empty">{t('compute.vault.empty')}</div>}
            {artifacts.map(art => {
              return (
                <div
                  key={art.artifact_id}
                  className="text-xs space-y-2"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                      <span className="font-semibold text-ink text-sm">{art.model_name}</span>
                      <Tag>{art.version}</Tag>
                      <Tag>{art.framework}</Tag>
                    </div>

                    <button
                      disabled
                      title={t('compute.vault.verifyUnwired')}
                      className="sf-btn sf-btn-quiet sf-btn-sm"
                    >
                      <span>{t('compute.vault.verifyUnwired')}</span>
                    </button>
                  </div>

                  <div className="text-[12px] text-ink-2 [overflow-wrap:anywhere]">
                    <span className="text-ink-4">{t('compute.vault.storage')}</span>
                    <span className="font-code">{art.storage_path}</span>
                    <span className="text-ink-4 ml-2">{t('compute.vault.bytes', { n: art.weights_size_bytes })}</span>
                  </div>

                  <div className="sf-well p-3 text-[12px] break-all">
                    <span className="text-ink-3 font-semibold">{t('compute.vault.digest')}</span>
                    <span className="font-code text-ink-2">{art.weights_sha256}</span>
                  </div>

                  <div className="text-[12px] text-ink-3 [overflow-wrap:anywhere]">
                    {t('compute.vault.features', { n: art.feature_schema.length, list: art.feature_schema.join(', ') })}
                  </div>
                </div>
              );
            })}
          </div>
        </Panel>

        {/* Column 2: Unified Engine Execution & Worker Task Dispatcher */}
        <Panel title={t('compute.engine.title')} meta={t('compute.engine.desc')}>
          <form onSubmit={handleDispatchTask} className="text-xs space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="sf-label" htmlFor="compute-artifact">{t('compute.engine.artifact')}</label>
                <select
                  id="compute-artifact"
                  value={selectedArtifactId}
                  onChange={e => setSelectedArtifactId(e.target.value)}
                  className="sf-field w-full"
                >
                  {artifacts.map(a => (
                    <option key={a.artifact_id} value={a.artifact_id}>
                      {a.model_name} ({a.version})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="sf-label" htmlFor="compute-operation">{t('compute.engine.operation')}</label>
                <select
                  id="compute-operation"
                  value={taskType}
                  onChange={e => {
                    const val = e.target.value as any;
                    setTaskType(val);
                    if (val === 'INFER') setTaskPriority('CRITICAL_INFERENCE');
                    else if (val === 'EVALUATE') setTaskPriority('HIGH_EVALUATION');
                    else setTaskPriority('BACKGROUND_TRAINING');
                  }}
                  className="sf-field w-full"
                >
                  <option value="INFER">{t('compute.engine.optInfer')}</option>
                  <option value="EVALUATE">{t('compute.engine.optEvaluate')}</option>
                  <option value="TRAIN">{t('compute.engine.optTrain')}</option>
                </select>
              </div>
            </div>

            <div>
              <label className="sf-label" htmlFor="compute-priority">{t('compute.engine.priority')}</label>
              <select
                id="compute-priority"
                value={taskPriority}
                onChange={e => setTaskPriority(e.target.value as any)}
                className="sf-field w-full"
              >
                <option value="CRITICAL_INFERENCE">{t('compute.engine.optCritical')}</option>
                <option value="HIGH_EVALUATION">{t('compute.engine.optHigh')}</option>
                <option value="BACKGROUND_TRAINING">{t('compute.engine.optBackground')}</option>
              </select>
            </div>

            <button
              type="submit"
              disabled={executing || !selectedArtifactId}
              className="sf-btn sf-btn-action"
            >
              <span>{executing ? t('compute.engine.executing') : t('compute.engine.dispatch', { type: taskType })}</span>
            </button>
          </form>

          {/* Execution Result Display */}
          {lastResult && (
            <div className="sf-well p-4 mt-6 text-xs space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold text-ink">{t('compute.engine.result', { type: lastResult.type })}</span>
                <span className="text-[12px] text-up">{t('compute.engine.completed')}</span>
              </div>

              {lastResult.type === 'INFER' && (
                <div className="space-y-1.5 text-[12px]">
                  <div>
                    <span className="text-ink-3">{t('compute.engine.latency')}</span>
                    <span className="text-ink font-semibold tabular-nums">{lastResult.data.latency_microseconds} μs</span>
                  </div>
                  <div className="[overflow-wrap:anywhere]">
                    <span className="text-ink-3">{t('compute.engine.predictions')}</span>
                    <span className="text-sim font-semibold tabular-nums">{JSON.stringify(lastResult.data.predictions)}</span>
                  </div>
                  <div className="[overflow-wrap:anywhere]">
                    <span className="text-ink-3">{t('compute.engine.confidence')}</span>
                    <span className="text-sim tabular-nums">{JSON.stringify(lastResult.data.confidence_scores)}</span>
                  </div>
                </div>
              )}

              {lastResult.type === 'EVALUATE' && (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-[12px]">
                  <div>
                    <span className="text-ink-3">IC: </span>
                    <span className="text-ink font-semibold tabular-nums">{lastResult.data.metrics.information_coefficient}</span>
                  </div>
                  <div>
                    <span className="text-ink-3">{t('compute.engine.netEdge')}</span>
                    <span className="text-ink font-semibold tabular-nums">{lastResult.data.metrics.net_edge_bps} bps</span>
                  </div>
                  <div>
                    <span className="text-ink-3">{t('compute.engine.sharpe')}</span>
                    <span className="text-ink font-semibold tabular-nums">{lastResult.data.metrics.annualized_sharpe}</span>
                  </div>
                  <div>
                    <span className="text-ink-3">{t('compute.engine.gate')}</span>
                    <span className={`font-semibold ${lastResult.data.metrics.meets_production_gate ? 'text-up' : 'text-down'}`}>
                      {lastResult.data.metrics.meets_production_gate ? t('compute.engine.passed') : t('compute.engine.rejected')}
                    </span>
                  </div>
                </div>
              )}

              {lastResult.type === 'QUEUED_TASK' && (
                <div className="text-[12px] text-ink-2">
                  {t('compute.engine.taskAccepted', { id: lastResult.data.task_id, status: lastResult.data.status })}
                </div>
              )}
            </div>
          )}

          {/* Recent Worker Tasks */}
          <div className="mt-6 space-y-2">
            <h4 className="sf-subhead">{t('compute.engine.recent', { n: tasks.length })}</h4>
            <div className="max-h-48 overflow-y-auto text-[12px]">
              {tasks.length === 0 ? (
                <div className="sf-empty">{t('compute.engine.noTasks')}</div>
              ) : (
                <div className="sf-rows">
                  {tasks.slice(-4).reverse().map(tk => (
                    <div key={tk.task_id} className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <span className="font-semibold text-ink">{tk.task_type}</span>
                        <span className="text-[12px] text-ink-4 ml-1.5">[{tk.priority}]</span>
                      </div>
                      <div className="flex items-center gap-3">
                        <span className="text-[12px] text-ink-3 tabular-nums">{tk.allocated_memory_mb} MB</span>
                        <Tag tone={taskTone(tk.status)}>{tk.status}</Tag>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </Panel>
      </div>
    </div>
  );
};
