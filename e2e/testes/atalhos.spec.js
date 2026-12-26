import { expect, test } from '@playwright/test';
import { abrirInicio } from './apoio.js';

test('cria e remove um atalho para um endereço de fora', async ({ page }) => {
  await abrirInicio(page);
  await page.getByRole('button', { name: 'Novo atalho' }).click();
  const janela = page.getByRole('dialog', { name: 'Novo atalho' });
  await janela.getByLabel('Nome').fill('NAS da sala');
  await janela.getByLabel('Endereço').fill('javascript://alert(1)');
  await janela.getByRole('button', { name: 'Criar atalho' }).click();
  await expect(janela.getByRole('alert')).toContainText('Endereço inválido');
  await janela.getByLabel('Endereço').fill('192.168.0.20:8080');
  await janela.getByRole('button', { name: 'Criar atalho' }).click();
  await expect(janela).toBeHidden();

  const atalho = page.getByRole('link', { name: 'NAS da sala' });
  await expect(atalho).toHaveAttribute('href', /^http:\/\/192\.168\.0\.20:8080\/?$/);
  await page.getByRole('button', { name: 'Detalhes e controles de NAS da sala' }).click();
  await page.getByRole('button', { name: 'Remover atalho' }).click();
  await expect(atalho).toBeHidden();
});
