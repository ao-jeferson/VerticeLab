// Tela Unir volumes (cartão #8): candidatos com motivo de recusa, plano conferido e senha antes de unir.
// Rodar: npm run build && node e2e/uniao-discos.mjs
// API simulada por rotas; sem servidor real. Capturas em e2e/capturas/ (fora do repositório).
import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
const { chromium } = require('playwright');
import { createServer } from 'node:http';
import { readFile, mkdir } from 'node:fs/promises';
import { join, extname, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import assert from 'node:assert/strict';

const here = dirname(fileURLToPath(import.meta.url));
const dist = join(here, '..', 'dist');
const shots = join(here, 'capturas');
await mkdir(shots, { recursive: true });

const types = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml', '.woff2': 'font/woff2', '.png': 'image/png', '.json': 'application/json' };
const server = createServer(async (req, res) => {
  const path = new URL(req.url, 'http://x').pathname;
  if (path.startsWith('/api/')) { res.writeHead(404); res.end('{}'); return; }
  try {
    const file = path === '/' ? 'index.html' : path.slice(1);
    res.writeHead(200, { 'content-type': types[extname(file)] || 'application/octet-stream' });
    res.end(await readFile(join(dist, file)));
  } catch {
    res.writeHead(200, { 'content-type': 'text/html' });
    res.end(await readFile(join(dist, 'index.html')));
  }
});
await new Promise((r) => server.listen(0, r));
const base = `http://127.0.0.1:${server.address().port}/`;

// Volumes parecidos com um servidor real: dois discos elegíveis, um já unido, o do sistema e um somente leitura.
const volume = (mount, disk, extra = {}) => ({ mount, fs: 'ext4', disks: [disk], total_gb: 931.5, used_gb: 412.3, percent: 44.3, eligible: true, reasons: [], ...extra });
const CANDIDATES = {
  volumes: [
    volume('/srv/discos/principal', 'sda'),
    volume('/srv/discos/fotos', 'sdb'),
    volume('/mnt/backup-externo', 'sdc'),
    volume('/srv/ro', 'sdd', { eligible: false, reasons: ['somente leitura'] }),
    volume('/srv/antigo', 'sde', { eligible: false, reasons: ['já faz parte de uma união'] }),
    volume('/', 'sdf', { eligible: false, reasons: ['fora de /srv e /mnt (sistema e apps ficam de fora)'] }),
  ],
  unions: [{ sources: ['/srv/antigo', '/srv/outro'], target: '/srv/todos-antigos' }],
};
const PLAN = (branches) => ({
  target: '/srv/todos',
  branches: branches.map((m) => ({ mount: m, fs: 'ext4', disks: [m.includes('fotos') ? 'sdb' : 'sda'], total_gb: 931.5, used_gb: 412.3, percent: 44.3, smart: [] })),
  warnings: [
    'Nada é formatado nem apagado. Os arquivos continuam em cada disco.',
    'Sem redundância: se um disco falhar, só os arquivos que estavam nele se perdem. Tenha backup no Kopia antes.',
    'Arquivos novos vão para o volume com mais espaço livre.',
  ],
  errors: [],
  can_apply: true,
  token: 'tok-e2e',
});

const browser = await chromium.launch();
const results = [];

async function scenario(name, viewport, prefix) {
  const ctx = await browser.newContext({ viewport, deviceScaleFactor: 2, locale: 'pt-BR' });
  const page = await ctx.newPage();
  const pageErrors = [];
  page.on('pageerror', (e) => pageErrors.push(e.message));
  const calls = [];
  await page.route('**/api/**', async (route) => {
    const req = route.request();
    const path = new URL(req.url()).pathname;
    const body = req.postData() ? JSON.parse(req.postData()) : null;
    calls.push({ path, body });
    const reply = (status, json) => route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(json) });
    if (path === '/api/setup/status') return reply(200, { db_ok: true, complete: true });
    if (path === '/api/setup/public-address') return reply(200, { open: false });
    if (path === '/api/auth/me') return reply(200, { username: 'ana', role: 'admin', must_change_password: false, language: 'pt-BR' });
    if (path === '/api/host/admin') return reply(200, {
      hostname: 'servidor-casa', timezone: 'America/Sao_Paulo', timezones: ['America/Sao_Paulo'],
      kernel: '6.8.0', os: 'Debian 13', uptime_seconds: 86400, reboot_required: false,
      audit: [], docker: { version: '29.1' }, release: '4.9.1',
      updates: { supported: false, packages: [], automatic: false, state: 'idle', log: '', checked_at: null },
    });
    if (path === '/api/host/union/candidates') return reply(200, CANDIDATES);
    if (path === '/api/host/union/plan') return reply(200, PLAN(body.branches));
    if (path === '/api/host/union/mount') return reply(200, { message: `União criada em ${body.target}.` });
    return reply(404, { detail: 'não simulado' });
  });
  await page.goto(base);
  await page.getByRole('button', { name: /Mais/ }).last().click();
  await page.getByRole('button', { name: /Configura/ }).first().click();
  await page.locator('nav button').filter({ has: page.locator(':scope', { hasText: /^\s*Administração\s*$/ }) }).first().click().catch(async () => {
    await page.evaluate(() => [...document.querySelectorAll('nav button')].find((b) => b.textContent.trim() === 'Administração').click());
  });
  await page.waitForTimeout(800);
  await page.waitForTimeout(1500);
  const panel = page.locator('.panel', { hasText: 'Unir volumes' });
  await panel.scrollIntoViewIfNeeded();
  await panel.getByText('somente leitura').waitFor();

  // Recusas aparecem antes de qualquer confirmação.
  assert.ok(await panel.getByText('Não entra: somente leitura').isVisible(), 'mostra o motivo somente leitura');
  assert.ok(await panel.getByText('Não entra: já faz parte de uma união').isVisible(), 'mostra o motivo já unido');
  assert.ok(await panel.getByText('Não entra: fora de /srv e /mnt').isVisible(), 'mostra o motivo do sistema');
  assert.equal(await panel.getByRole('checkbox', { disabled: true }).count(), 3, 'volumes recusados não podem ser marcados');

  await panel.getByRole('checkbox').nth(0).check();
  await panel.getByRole('checkbox').nth(1).check();
  await panel.getByRole('button', { name: 'Conferir plano' }).click();
  await panel.getByText('Vai unir').waitFor();
  await panel.screenshot({ path: join(shots, `${prefix}-plano.png`) });
  const confirmar = panel.getByRole('button', { name: 'Unir volumes' });
  await confirmar.evaluate((el) => el.scrollIntoView({ block: 'center' }));
  await page.waitForTimeout(300);
  if (viewport.width < 768) {
    // No celular a navegação é uma barra fixa embaixo: o botão de unir tem de ficar acima dela.
    const barra = await page.getByRole('button', { name: 'Mais' }).last().boundingBox();
    const botao = await confirmar.boundingBox();
    assert.ok(botao.y + botao.height < barra.y, 'o botão de unir fica acima da barra de navegação');
  }
  await page.screenshot({ path: join(shots, `${prefix}-fim-do-plano.png`) });

  await panel.getByRole('button', { name: 'Unir volumes' }).click();
  const dialog = page.getByRole('dialog');
  await dialog.waitFor();
  await page.screenshot({ path: join(shots, `${prefix}-confirmacao.png`) });
  await dialog.getByRole('button', { name: 'Cancelar' }).click().catch(async () => page.keyboard.press('Escape'));
  assert.equal(calls.filter((c) => c.path === '/api/host/union/mount').length, 0, 'sem senha, nada é unido');
  assert.deepEqual(pageErrors, [], 'a tela não gera erro na página');
  results.push(name);
  await ctx.close();
}

await scenario('tela no celular', { width: 390, height: 844 }, 'uniao-celular');
await scenario('tela no desktop', { width: 1280, height: 800 }, 'uniao-desktop');

await browser.close();
server.close();
console.log(results.map((r) => `ok - ${r}`).join('\n'));
console.log(`${results.length} cenários passaram.`);
