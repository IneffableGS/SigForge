#!/usr/bin/env node

/**
 * SigForge Native Executable Entry Point
 * Phase 5 Terminal Toolchain (sf / sigforge)
 */

import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { spawn } from 'node:child_process';
import { existsSync } from 'node:fs';

const __dirname = dirname(fileURLToPath(import.meta.url));
const cliTs = join(__dirname, '../src/cli/index.ts');
const localTsx = join(__dirname, '../node_modules/.bin/tsx');

const runner = existsSync(localTsx) ? localTsx : 'npx';
const runnerArgs = runner === localTsx ? [cliTs, ...process.argv.slice(2)] : ['tsx', cliTs, ...process.argv.slice(2)];

const proc = spawn(runner, runnerArgs, {
  stdio: 'inherit',
  env: process.env,
});

proc.on('exit', (code) => {
  process.exit(code ?? 0);
});
