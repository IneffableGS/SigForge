import express from 'express';
import { createServer as createViteServer } from 'vite';
import { ResearchService } from './src/server/services/ResearchService.js';
import { GovernanceService } from './src/server/services/GovernanceService.js';
import { SimulationService } from './src/server/services/SimulationService.js';
import { ModelRegistryService } from './src/server/services/ModelRegistryService.js';
import { AuditObservabilityService } from './src/server/services/AuditObservabilityService.js';
import { BaselineService } from './src/server/services/BaselineService.js';
import { ResearchP1Service } from './src/server/services/ResearchP1Service.js';
import { StrategyLifecycleService } from './src/server/services/StrategyLifecycleService.js';
import { ComputeInfraService } from './src/server/services/ComputeInfraService.js';
import { BinanceService } from './src/server/services/BinanceService.js';
import { DecisionPipelineService } from './src/server/services/DecisionPipelineService.js';
import { NotificationService } from './src/server/services/NotificationService.js';
import { createApiRouter } from './src/server/routes/api.js';

async function startServer() {
  const app = express();
  const PORT = Number(process.env.PORT) || 3000;

  app.use(express.json());

  // Initialize Core Services
  const researchService = new ResearchService();
  const governanceService = new GovernanceService();
  const simulationService = new SimulationService(governanceService);
  const modelRegistryService = new ModelRegistryService(researchService);
  const auditObservabilityService = new AuditObservabilityService(
    governanceService,
    researchService,
    simulationService,
    modelRegistryService
  );
  const baselineService = new BaselineService(researchService, governanceService);
  const researchP1Service = new ResearchP1Service(researchService);
  const strategyLifecycleService = new StrategyLifecycleService(governanceService);
  const computeInfraService = new ComputeInfraService();
  const binanceService = new BinanceService();
  const metadataRegistry = binanceService.getMetadataRegistry();
  const decisionPipelineService = new DecisionPipelineService(binanceService, metadataRegistry);
  const notificationService = new NotificationService();

  // Mount Application REST API
  app.use(
    '/api',
    createApiRouter(
      researchService,
      governanceService,
      simulationService,
      modelRegistryService,
      auditObservabilityService,
      baselineService,
      researchP1Service,
      strategyLifecycleService,
      computeInfraService,
      binanceService,
      metadataRegistry,
      decisionPipelineService,
      notificationService
    )
  );

  // Mount Vite or static build
  if (process.env.NODE_ENV !== 'production') {
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  } else {
    app.use(express.static('dist'));
  }

  app.listen(PORT, '0.0.0.0', () => {
    console.log(`SigForge Unified Quant Platform active on http://0.0.0.0:${PORT}`);
  });
}

startServer().catch(err => {
  console.error('Failed to start server:', err);
  process.exit(1);
});
