import { defineConfig, devices } from '@playwright/test';
import { PAINEL, SESSAO } from './servidor/config.js';

const comSessao = { storageState: SESSAO };

// Um servidor só, com estado: os fluxos rodam em ordem, um por vez. As dependências fazem
// `--project=backup`, por exemplo, instalar o painel e o app antes, sem rodar o resto.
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
    { name: 'assistente', testMatch: 'assistente.spec.js' },
    { name: 'loja', testMatch: 'loja.spec.js', dependencies: ['assistente'], use: comSessao },
    { name: 'app', testMatch: 'app.spec.js', dependencies: ['loja'], use: comSessao },
    { name: 'backup', testMatch: 'backup.spec.js', dependencies: ['loja'], use: comSessao },
    { name: 'widgets', testMatch: 'widgets.spec.js', dependencies: ['assistente'], use: comSessao },
    { name: 'busca', testMatch: 'busca.spec.js', dependencies: ['loja'], use: comSessao },
    // Por último: a troca de senha encerra as outras sessões.
    { name: 'senha', testMatch: 'senha.spec.js', dependencies: ['app', 'backup', 'widgets', 'busca'] },
  ],
});
