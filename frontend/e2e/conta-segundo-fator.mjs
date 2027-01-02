// Conta: ligar o segundo fator (chave manual, código, códigos de recuperação uma vez) e desligar com a senha.
// Rodar: npm run build && node e2e/conta-segundo-fator.mjs
// API simulada por rotas do Playwright; sem servidor real. Capturas em e2e/capturas/ (fora do repositório).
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
    const body = await readFile(join(dist, file));
    res.writeHead(200, { 'content-type': types[extname(file)] || 'application/octet-stream' });
    res.end(body);
  } catch {
    res.writeHead(200, { 'content-type': 'text/html' });
    res.end(await readFile(join(dist, 'index.html')));
  }
});
await new Promise((r) => server.listen(0, r));
const base = `http://127.0.0.1:${server.address().port}/`;

const RECOVERY = ['k3m9-tq2a', 'bx7p-44vn', 'h2wd-91ce', 'r8ty-f0kl', 'v5sa-m3gu', 'n6qe-w1zo', 'd4hj-x7bi', 'p9lc-s2ry'];
const browser = await chromium.launch();
const results = [];

// Na aba Mais, o cartão da conta abre direto a seção de sessão e segundo fator.
async function openAccount(page) {
  await page.getByRole('button', { name: /Mais|More|Más/ }).last().click();
  await page.getByRole('button', { name: /conta e sessão|account and session|cuenta y sesión/i }).click();
}

async function scenario(name, viewport, prefix, run) {
  const ctx = await browser.newContext({ viewport, deviceScaleFactor: 2, locale: 'pt-BR' });
  const page = await ctx.newPage();
  const state = { enabled: false, calls: [] };
  await page.route('**/api/**', async (route) => {
    const req = route.request();
    const path = new URL(req.url()).pathname;
    const body = req.postData() ? JSON.parse(req.postData()) : null;
    state.calls.push({ method: req.method(), path, body });
    const reply = (status, json) => route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(json) });
    if (path === '/api/setup/status') return reply(200, { db_ok: true, complete: true });
    if (path === '/api/setup/public-address') return reply(200, { open: false });
    if (path === '/api/auth/me') return reply(200, { username: 'ana', role: 'admin', must_change_password: false, language: 'pt-BR' });
    if (path === '/api/auth/totp' && req.method() === 'GET') return reply(200, { enabled: state.enabled });
    if (path === '/api/auth/totp/setup') return reply(200, { secret: 'JBSW Y3DP EHPK 3PXP', uri: 'otpauth://totp/VerticeLab:ana?secret=JBSWY3DPEHPK3PXP' });
    if (path === '/api/auth/totp/enable') {
      if (body?.code !== '123456') return reply(400, { detail: 'Código inválido' });
      state.enabled = true;
      return reply(200, { recovery_codes: RECOVERY });
    }
    if (path === '/api/auth/totp/disable') {
      if (body?.password !== 'senha-certa') return reply(403, { detail: 'Senha incorreta' });
      state.enabled = false;
      return reply(200, {});
    }
    return reply(404, { detail: 'não simulado' });
  });
  await page.goto(base);
  await openAccount(page);
  await page.getByText(/Segundo fator|Second factor|Segundo factor/).first().waitFor();
  await run(page, state, prefix);
  await ctx.close();
}

await scenario('ligar com chave e códigos', { width: 390, height: 844 }, 'conta-celular', async (page, state, prefix) => {
  await page.getByRole('button', { name: /Ligar segundo fator|Turn on second factor|Activar segundo factor/ }).click();
  await page.locator('.totp .qr svg').waitFor();
  assert.equal(await page.locator('.totp .qr svg').count(), 1, 'mostra o QR code do segundo fator');
  await page.locator('.totp').screenshot({ path: join(shots, `${prefix}-chave.png`) });
  assert.equal(await page.locator('code.key').isVisible(), false, 'chave manual nasce recolhida');
  await page.getByText(/Chave manual|Manual key|Clave manual/).first().click();
  const key = await page.locator('code.key').innerText();
  assert.match(key, /JBSW/, 'mostra a chave manual ao abrir');
  await page.getByLabel(/Código de 6 dígitos|6-digit code|Código de 6 dígitos/).fill('000000');
  await page.getByRole('button', { name: /Confirmar e ligar|Confirm and turn on|Confirmar y activar/ }).click();
  await page.getByText(/Ja guardei|I saved the codes|Ya guardé/).first().waitFor().catch(() => {});
  assert.equal(await page.locator('.codes li').count(), 0, 'com código errado não mostra códigos');
  await page.getByLabel(/Código de 6 dígitos|6-digit code|Código de 6 dígitos/).fill('123456');
  await page.getByRole('button', { name: /Confirmar e ligar|Confirm and turn on|Confirmar y activar/ }).click();
  await page.locator('.codes li').first().waitFor();
  await page.locator('.totp').screenshot({ path: join(shots, `${prefix}-codigos.png`) });
  assert.equal(await page.locator('.codes li').count(), 8, 'mostra os 8 códigos de recuperação');
  await page.getByRole('button', { name: /Guardei os códigos|I saved the codes|Ya guardé/ }).click();
  assert.equal(await page.locator('.codes li').count(), 0, 'códigos somem depois de guardados');
  assert.equal(state.enabled, true);
  results.push('ligar com chave e códigos');
});

await scenario('desligar com a senha', { width: 1280, height: 800 }, 'conta-desktop', async (page, state, prefix) => {
  state.enabled = true;
  await page.reload();
  await openAccount(page);
  await page.getByRole('button', { name: /Desligar segundo fator|Turn off second factor|Desactivar segundo factor/ }).click();
  await page.locator('.totp').screenshot({ path: join(shots, `${prefix}-desligar.png`) });
  await page.getByLabel(/Senha atual|Current password|Contraseña actual/).fill('senha-errada');
  await page.getByRole('button', { name: /^Desligar$|^Turn off$|^Desactivar$/ }).click();
  await page.getByRole('alert').waitFor();
  assert.equal(state.enabled, true, 'senha errada não desliga');
  await page.getByLabel(/Senha atual|Current password|Contraseña actual/).fill('senha-certa');
  await page.getByRole('button', { name: /^Desligar$|^Turn off$|^Desactivar$/ }).click();
  await page.getByRole('button', { name: /Ligar segundo fator|Turn on second factor|Activar segundo factor/ }).waitFor();
  assert.equal(state.enabled, false, 'senha certa desliga');
  results.push('desligar com a senha');
});

await browser.close();
server.close();
console.log(results.map((r) => `ok - ${r}`).join('\n'));
console.log(`${results.length} cenários passaram.`);
