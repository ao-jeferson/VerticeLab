import { expect, test } from '@playwright/test';
import { ADMIN, SENHA_NOVA } from '../servidor/config.js';
import { abrirAjustes, entrar } from './apoio.js';

// O último: apaga a instalação. O teste de senha pode ter rodado antes ou não.
test('volta ao estado inicial, só com a palavra certa', async ({ page }) => {
  await page.goto('/');
  await entrar(page, ADMIN.usuario, ADMIN.senha);
  const inicio = page.getByRole('heading', { name: 'Início', level: 1 });
  await expect(inicio.or(page.getByRole('alert'))).toBeVisible();
  if (!(await inicio.isVisible())) await entrar(page, ADMIN.usuario, SENHA_NOVA);
  await expect(inicio).toBeVisible();

  await abrirAjustes(page, 'Administração');
  const apagar = page.getByRole('button', { name: 'Voltar ao estado inicial' });
  await expect(apagar).toBeDisabled();
  await page.getByLabel('Digite RESETAR para confirmar').fill('resetar');
  await expect(apagar).toBeDisabled();
  await page.getByLabel('Digite RESETAR para confirmar').fill('RESETAR');
  await apagar.click();
  await expect(page.getByRole('heading', { name: 'Administrador' })).toBeVisible();
  expect((await page.request.get('/api/containers')).status()).toBe(401);
});
