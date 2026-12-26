import { expect, test } from '@playwright/test';
import { APP } from '../servidor/config.js';
import { abrirInicio, abrirPainelDoApp, irPara } from './apoio.js';

test('mostra o uso do servidor e dos apps, com os números em tabela', async ({ page }) => {
  test.setTimeout(400_000);
  await abrirInicio(page);
  await irPara(page, 'Histórico');
  // A primeira média do servidor sai alguns minutos depois de o painel iniciar.
  await expect(page.getByRole('img', { name: /^Processador\./ })).toBeVisible({ timeout: 200_000 });
  await expect(page.getByRole('img', { name: /^Memória\./ })).toBeVisible();
  const tabela = page.getByText('Ver em tabela').first();
  await tabela.click();
  await expect(page.getByRole('cell', { name: /%$/ }).first()).toBeVisible();
  await page.getByRole('button', { name: '7 dias' }).click();
  await expect(page.getByRole('button', { name: '7 dias' })).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByRole('img', { name: /^Processador\./ })).toBeVisible();

  await page.getByRole('row').getByRole('button', { name: APP.nome }).click({ timeout: 150_000 });
  await expect(page.getByRole('dialog', { name: `App ${APP.nome}` }).getByRole('tab', { name: 'Gráficos' })).toHaveAttribute('aria-selected', 'true');
});

test('os gráficos do app abrem no painel dele', async ({ page }) => {
  test.setTimeout(240_000);
  const painel = await abrirPainelDoApp(page);
  await painel.getByRole('tab', { name: 'Gráficos' }).click();
  await expect(painel.getByRole('img', { name: /^Memória\./ })).toBeVisible({ timeout: 200_000 });
});

test('busca nas atividades', async ({ page }) => {
  await abrirInicio(page);
  await irPara(page, 'Histórico');
  const atividades = page.locator('section').filter({ has: page.getByRole('heading', { name: 'Atividades' }) }).last();
  await expect(atividades.getByRole('listitem').first()).toBeVisible();
  await atividades.getByLabel('Buscar nas atividades').fill(APP.id);
  await expect(async () => {
    const textos = await atividades.getByRole('listitem').allInnerTexts();
    expect(textos.length).toBeGreaterThan(0);
    for (const t of textos) expect(t.toLowerCase()).toContain(APP.id);
  }).toPass();
  await atividades.getByLabel('Buscar nas atividades').fill('zzqqxx');
  await expect(atividades.getByText('Nada encontrado para essa busca.')).toBeVisible();
});

test('a lista de atividades troca o tamanho da página e lembra a escolha', async ({ page }) => {
  await abrirInicio(page);
  await irPara(page, 'Histórico');
  const atividades = page.locator('section').filter({ has: page.getByRole('heading', { name: 'Atividades' }) }).last();
  await expect(atividades.getByRole('listitem').first()).toBeVisible();
  await atividades.getByLabel('Mostrar').selectOption('10');
  await expect(async () => expect(await atividades.getByRole('listitem').count()).toBeLessThanOrEqual(10)).toPass({ timeout: 15_000 });
  await page.reload();
  await irPara(page, 'Histórico');
  const depois = page.locator('section').filter({ has: page.getByRole('heading', { name: 'Atividades' }) }).last();
  await expect(depois.getByLabel('Mostrar')).toHaveValue('10');
});
