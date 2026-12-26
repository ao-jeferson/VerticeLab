import { defineConfig, devices } from '@playwright/test';
import { PAINEL, SESSAO } from './servidor/config.js';

const comSessao = { storageState: SESSAO };

// Um servidor só, com estado: um fluxo por vez, nesta ordem. Todos partem do painel instalado e com um app,
// então `--project=backup` roda só o assistente, a Loja e o backup. Os que desfazem algo ficam no fim.
const COM_APP = ['app', 'terminal', 'atalhos', 'busca', 'widgets', 'versoes', 'arquivos', 'usuarios', 'alertas', 'historico',
  'aparencia', 'ajustes', 'operacao', 'celular', 'backup', 'atualizar', 'remover'];
const fluxo = (name, dependencies, use = {}) => ({ name, testMatch: `${name}.spec.js`, dependencies, use });

export default defineConfig({
  testDir: 'testes',
  outputDir: 'resultados',
  globalSetup: './servidor/subir.js',
  globalTeardown: './servidor/derrubar.js',
  workers: 1,
  fullyParallel: false,
  retries: 0,
  forbidOnly: !!process.env.CI,
  timeout: 60_000,
  expect: { timeout: 15_000 },
  reporter: [['list'], ['html', { outputFolder: 'relatorio', open: 'never' }]],
  use: {
    ...devices['Desktop Chrome'],
    viewport: { width: 1440, height: 900 },
    baseURL: PAINEL,
    actionTimeout: 15_000,
    locale: 'pt-BR',
    timezoneId: 'America/Sao_Paulo',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    launchOptions: { executablePath: process.env.E2E_CHROMIUM || undefined },
  },
  projects: [
    fluxo('assistente', []),
    fluxo('loja', ['assistente'], comSessao),
    ...COM_APP.map((nome) => fluxo(nome, ['loja'], comSessao)),
    // Encerram as outras sessões e apagam a instalação.
    fluxo('senha', ['loja']),
    fluxo('reset', ['loja']),
  ],
});
