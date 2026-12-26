import { expect, test } from '@playwright/test';
import { ADMIN, APP } from '../servidor/config.js';
import { abrirPainelDoApp, esperarApp } from './apoio.js';

test('lê, filtra e pausa o log do app', async ({ page, request }) => {
  await esperarApp(request);
  const painel = await abrirPainelDoApp(page);
  await painel.getByRole('tab', { name: 'Logs' }).click();
  const log = painel.getByLabel(`Log de ${APP.id}`);
  await expect(log).toContainText('Uvicorn running');
  await painel.getByLabel('Filtrar linhas').fill('uvicorn running');
  await expect(log).toHaveText(/^[^\n]*Uvicorn running[^\n]*(\n[^\n]*Uvicorn running[^\n]*)*$/);
  await painel.getByLabel('Filtrar linhas').fill('zzqqxx');
  await expect(log).toHaveText('Nenhuma linha com este texto nas últimas 500.');
  await painel.getByRole('button', { name: 'Ao vivo' }).click();
  await expect(painel.getByRole('button', { name: 'Pausado' })).toHaveAttribute('aria-pressed', 'false');
});

test('abre o terminal só com a senha certa e roda um comando', async ({ page }) => {
  const painel = await abrirPainelDoApp(page);
  await painel.getByRole('tab', { name: 'Terminal' }).click();
  await painel.getByLabel('Sua senha').fill('senha-errada');
  await painel.getByRole('button', { name: 'Abrir terminal' }).click();
  await expect(painel.getByRole('alert')).toBeVisible();
  await painel.getByLabel('Sua senha').fill(ADMIN.senha);
  await painel.getByRole('button', { name: 'Abrir terminal' }).click();
  await expect(painel.getByRole('button', { name: 'Encerrar' })).toBeVisible();
  // A conta prova que o comando rodou: o texto digitado também aparece na tela.
  await page.keyboard.type('echo resultado-$((40+2))\n');
  await expect(painel.locator('.xterm-rows')).toContainText('resultado-42');
  await painel.getByRole('button', { name: 'Encerrar' }).click();
  await expect(painel.getByRole('status')).toHaveText('Terminal encerrado.');
});
