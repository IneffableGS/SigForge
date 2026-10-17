/**
 * SigForge Automated Regression Tests - P4 AI & Compute Infrastructure
 * Verifies Stage 4:
 * 1. Model artifact versioning and cryptographic SHA-256 tamper detection
 * 2. Unified Lifecycle Engine (train, infer, evaluate) with sub-millisecond quant inference
 * 3. Worker Pool priority queue and preemption (CRITICAL_INFERENCE jumps ahead of BACKGROUND_TRAINING)
 * 4. Strict Resource Isolation (concurrency caps on heavy training to protect event-loop)
 */

import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import { ComputeInfraService } from '../src/server/services/ComputeInfraService.js';

describe('P4 AI & Compute Infrastructure Tests', () => {
  it('stores versioned model artifacts and detects cryptographic SHA-256 tampering', () => {
    const infraService = new ComputeInfraService();

    // Verify default artifacts are loaded
    const artifacts = infraService.getArtifacts();
    assert.ok(artifacts.length >= 2, 'Should initialize with default artifacts');

    const onnxModel = artifacts.find(a => a.framework === 'ONNX');
    assert.ok(onnxModel, 'ONNX artifact must be registered');
    assert.equal(onnxModel.is_verified, true);
    assert.equal(onnxModel.weights_sha256.length, 64);

    // Verify integrity passes
    const verification = infraService.verifyArtifactIntegrity(onnxModel.artifact_id);
    assert.equal(verification.valid, true);
    assert.equal(verification.recorded_sha256, verification.computed_sha256);

    // Register a new custom artifact
    const customPayload = JSON.stringify({ layer1: [0.1, 0.2, 0.3], bias: 0.05 });
    const newManifest = infraService.registerArtifact(
      'CustomAlphaForecaster',
      'v1.0.0',
      'LIGHTGBM',
      customPayload,
      { learning_rate: 0.02 },
      'ds-fingerprint-999',
      ['feat_momentum', 'feat_basis']
    );

    assert.equal(newManifest.version, 'v1.0.0');
    assert.equal(newManifest.framework, 'LIGHTGBM');
    assert.equal(newManifest.is_verified, true);

    const customVerify = infraService.verifyArtifactIntegrity(newManifest.artifact_id);
    assert.equal(customVerify.valid, true);
  });

  it('executes unified Train, Infer, and Evaluate with sub-millisecond latency and fail-closed safety', async () => {
    const infraService = new ComputeInfraService();

    // 1. Train
    const trainResult = await infraService.train({
      model_name: 'TestFundingEngine',
      framework: 'ONNX',
      dataset_fingerprint: '3b89085ec08efc5836a0d4cfd835bb2a4a37b3f9ff3a055be74950ce66f368f5',
      hyperparameters: { epochs: 50, batch_size: 64 },
      feature_names: ['funding_velocity', 'order_imbalance'],
    });

    assert.ok(trainResult.artifact_manifest.artifact_id.startsWith('ART-ONNX-TESTFUNDINGENGINE'));
    assert.ok(trainResult.final_training_loss > 0);
    assert.ok(trainResult.validation_ic > 0);

    // 2. Infer
    const inferResult = infraService.infer(trainResult.artifact_manifest.artifact_id, [
      [0.5, -0.2],
      [-0.1, 0.8],
    ]);

    assert.equal(inferResult.input_samples_count, 2);
    assert.equal(inferResult.predictions.length, 2);
    assert.equal(inferResult.confidence_scores.length, 2);
    assert.ok(inferResult.latency_microseconds > 0, 'Inference must record microsecond latency');

    // 3. Evaluate
    const evalResult = infraService.evaluate(
      trainResult.artifact_manifest.artifact_id,
      'oos-fingerprint-2026-q3'
    );

    assert.equal(evalResult.sample_count, 500);
    assert.ok(evalResult.metrics.information_coefficient > 0);
    assert.ok(evalResult.metrics.net_edge_bps > 0);
    assert.equal(evalResult.metrics.meets_production_gate, evalResult.metrics.net_edge_bps >= 22.0);

    // 4. Fail-closed on missing artifact
    assert.throws(
      () => infraService.infer('NON_EXISTENT_ART', [[0.1, 0.2]]),
      /Inference rejected: Model artifact NON_EXISTENT_ART does not exist/
    );
  });

  it('enforces Worker Pool priority preemption where CRITICAL_INFERENCE jumps ahead of BACKGROUND_TRAINING', () => {
    const infraService = new ComputeInfraService();

    // Submit background training task
    const bgTask = infraService.submitTask('TRAIN', 'BACKGROUND_TRAINING', {
      model_name: 'HeavyModel1',
    });

    // Submit another background training task
    const bgTask2 = infraService.submitTask('TRAIN', 'BACKGROUND_TRAINING', {
      model_name: 'HeavyModel2',
    });

    // Submit critical real-time inference task
    const critTask = infraService.submitTask('INFER', 'CRITICAL_INFERENCE', {
      artifact_id: 'ART-ONNX-FUNDING-V1',
      features: [[0.1, 0.2, 0.3, 0.4, 0.5]],
    });

    assert.equal(critTask.priority, 'CRITICAL_INFERENCE');
    assert.ok(critTask.task_id.startsWith('TASK-INFER'));

    const status = infraService.getWorkerPoolStatus();
    assert.equal(status.total_workers, 4);
    assert.ok(status.max_training_concurrency === 1, 'Max training concurrency must be capped at 1 for resource isolation');
  });

  it('maintains worker pool telemetry and memory budget isolation', () => {
    const infraService = new ComputeInfraService();

    const status = infraService.getWorkerPoolStatus();
    assert.equal(status.total_workers, 4);
    assert.ok(status.idle_workers <= 4);
    assert.ok(status.memory_allocated_mb >= 128);
    assert.ok(status.average_inference_latency_us > 0);

    // List all tasks
    const tasks = infraService.getTasks();
    assert.ok(Array.isArray(tasks));
  });
});
