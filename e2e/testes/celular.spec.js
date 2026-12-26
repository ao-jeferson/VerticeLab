import { devices, expect, test } from '@playwright/test';
import { APP } from '../servidor/config.js';
import { esperarApp } from './apoio.js';

const { defaultBrowserType, ...celular } = devices['Pixel 7'];
test.use(celular);

test('usa as abas, as telas de Mais e o botão voltar', async ({ page, request }) => {
  await esperarApp(request);
  await page.goto('/');
  const abas = page.getByRole('navigation', { name: 'Navegação' });
  await expect(page.getByRole('heading', { name: 'Início', level: 1 })).toBeVisible();
  await expect(page.getByRole('link', { name: `${APP.nome}, Rodando` })).toHaveAttribute('href', APP.url);

  for (const nome of ['Loja', 'Alertas', 'Mais', 'Apps']) {
    await abas.getByRole('button', { name: nome }).click();
    await expect(abas.getByRole('button', { name: nome })).toHaveAttribute('aria-current', 'page');
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
  }
  await page.getByRole('button', { name: `Detalhes e controles de ${APP.nome}` }).click();
  const painel = page.getByRole('dialog', { name: `App ${APP.nome}` });
  await expect(painel.getByText('1 de 1 rodando')).toBeVisible();
  await page.goBack();
  await expect(painel).toBeHidden();
  await expect(page.getByRole('heading', { name: 'Apps', level: 1 })).toBeVisible();

  await abas.getByRole('button', { name: 'Mais' }).click();
  await page.getByRole('button', { name: 'Operação' }).click();
  await expect(page.getByRole('heading', { name: 'Visão Geral' })).toBeVisible();
  await page.goBack();
  await expect(page.getByRole('heading', { name: 'Mais', level: 1 })).toBeVisible();
});

test('nenhuma tela passa da largura do celular', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Início', level: 1 })).toBeVisible();
  const abas = page.getByRole('navigation', { name: 'Navegação' });
  for (const tela of ['Apps & GitOps', 'Arquivos', 'Operação', 'Histórico', 'Aparência', 'Configurações']) {
    await abas.getByRole('button', { name: 'Mais' }).click();
    await page.getByRole('main').getByRole('button', { name: tela }).click();
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
    const sobra = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(sobra, tela).toBeLessThanOrEqual(0);
  }
});
