// Login completo com segundo fator, no navegador: senha, depois código, e entrada no painel.
// Rodar: npm run build && node e2e/login-segundo-fator.mjs
// Usa o dist/ com a API simulada (rotas), sem servidor real. Grava capturas em e2e/capturas/.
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

const browser = await chromium.launch();
const results = [];

async function scenario(name, viewport, run) {
  const ctx = await browser.newContext({ viewport, deviceScaleFactor: 2 });
  const page = await ctx.newPage();
  const calls = [];
  await page.route('**/api/**', async (route) => {
    const req = route.request();
    const path = new URL(req.url()).pathname;
    const body = req.postData() ? JSON.parse(req.postData()) : null;
    calls.push({ path, body });
    const reply = (status, json) => route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(json) });
    if (path === '/api/setup/status') return reply(200, { db_ok: true, complete: true });
    if (path === '/api/auth/me') return reply(401, { detail: 'sessão necessária' });
    if (path === '/api/setup/public-address') return reply(200, { open: false });
    if (path === '/api/auth/login') return reply(200, { status: 'totp_required', pending: 'pend-e2e' });
    if (path === '/api/auth/login/totp') {
      if (body?.code === '123456' && body?.pending === 'pend-e2e') return reply(200, { username: 'ana', role: 'admin', must_change_password: false });
      return reply(401, { detail: 'Código inválido ou expirado. Volte e entre de novo.' });
    }
    return reply(200, {});
  });
  await page.goto(base);
  await run(page, calls);
  await ctx.close();
  results.push(name);
  console.log('ok -', name);
}

// 1. Código certo: o login termina e a chamada do código leva o pedido pendente.
await scenario('código certo entra no painel', { width: 390, height: 844 }, async (page, calls) => {
  await page.getByLabel(/usu/i).first().fill('ana').catch(() => {});
  await page.locator('input[type="password"]').first().fill('senha-e2e');
  await page.locator('form.login-form button[type="submit"]').click();
  await page.locator('#login-code').waitFor({ timeout: 10000 });
  await page.screenshot({ path: join(shots, 'login-codigo-celular.png') });
  await page.locator('#login-code').fill('123456');
  await page.locator('form.login-form button[type="submit"]').click();
  await page.waitForTimeout(800);
  const totp = calls.find((c) => c.path === '/api/auth/login/totp');
  assert.deepEqual(totp?.body, { pending: 'pend-e2e', code: '123456' });
  assert.equal(await page.locator('#login-code').count(), 0, 'a etapa do código deve sair depois de entrar');
});

// 2. Código errado: mostra a mensagem e volta ao início.
await scenario('código errado volta ao início com mensagem', { width: 1280, height: 800 }, async (page) => {
  await page.locator('input[type="password"]').first().fill('senha-e2e');
  await page.locator('form.login-form button[type="submit"]').click();
  await page.locator('#login-code').waitFor({ timeout: 10000 });
  await page.locator('#login-code').fill('000000');
  await page.locator('form.login-form button[type="submit"]').click();
  await page.locator('[role="alert"]').waitFor({ timeout: 10000 });
  await page.screenshot({ path: join(shots, 'login-codigo-desktop.png') });
  assert.equal(await page.locator('#login-code').count(), 0, 'pedido recusado volta ao início');
  assert.match(await page.locator('[role="alert"]').innerText(), /inválido ou expirado|invalid or expired|inválido o caducado/i);
});

// 3. Voltar: sai da etapa do código sem entrar.
await scenario('voltar sai da etapa do código', { width: 390, height: 844 }, async (page) => {
  await page.locator('input[type="password"]').first().fill('senha-e2e');
  await page.locator('form.login-form button[type="submit"]').click();
  await page.locator('#login-code').waitFor({ timeout: 10000 });
  await page.getByRole('button', { name: /voltar|back|volver/i }).click();
  assert.equal(await page.locator('#login-code').count(), 0);
});

await browser.close();
server.close();
console.log(`\n${results.length} cenários passaram.`);
