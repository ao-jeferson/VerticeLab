import { expect, test } from '@playwright/test';
import { APP } from '../servidor/config.js';
import { abrirBusca, abrirInicio } from './apoio.js';

test.beforeEach(async ({ page }) => {
  await abrirInicio(page);
  await expect(page.getByRole('link', { name: APP.nome })).toBeVisible();
});

test('acha o app instalado e abre os detalhes', async ({ page }) => {
  const busca = await abrirBusca(page);
  await busca.getByRole('combobox').fill('flat');
  await busca.getByRole('option', { name: `Detalhes de ${APP.nome}` }).click();
  await expect(busca).toBeHidden();
  await expect(page.getByRole('dialog', { name: `App ${APP.nome}` })).toBeVisible();
});

test('leva a uma tela pelo teclado, sem depender de acento', async ({ page }) => {
  const busca = await abrirBusca(page);
  await busca.getByRole('combobox').fill('historico');
  await expect(busca.getByRole('option', { selected: true })).toContainText('Histórico');
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { name: 'Histórico', level: 1 })).toBeVisible();
});

test('acha um ajuste por uma palavra relacionada', async ({ page }) => {
  const busca = await abrirBusca(page);
  await busca.getByRole('combobox').fill('trocar senha');
  await busca.getByRole('option', { name: /^Sessão/ }).click();
  await expect(page.getByRole('button', { name: 'Trocar senha' })).toBeVisible();
});

test('leva à instalação de um app da Loja', async ({ page }) => {
  const busca = await abrirBusca(page);
  await busca.getByRole('combobox').fill('vaultwarden');
  await busca.getByRole('option', { name: /^Instalar Vaultwarden/ }).click();
  await expect(page.getByRole('heading', { name: 'Vaultwarden', level: 1 })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Revisar instalação' })).toBeVisible();
});

test('avisa quando não encontra nada', async ({ page }) => {
  const busca = await abrirBusca(page);
  await busca.getByRole('combobox').fill('zzqqxx');
  await expect(busca.getByRole('status')).toHaveText('Nada encontrado para “zzqqxx”.');
  await busca.getByRole('button', { name: 'Esc' }).click();
  await expect(busca).toBeHidden();
});
