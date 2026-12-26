import { expect, test } from '@playwright/test';
import { abrirInicio } from './apoio.js';

// Cada teste adiciona e remove o próprio widget, pelas telas.
async function organizar(page) {
  await page.getByRole('button', { name: /^(Organizar|Adicionar previsão do tempo)/ }).click();
  const janela = page.getByRole('dialog', { name: 'Widgets do Início' });
  await expect(janela).toBeVisible();
  return janela;
}
const fechar = (janela) => janela.getByRole('button', { name: 'Fechar' }).click();

test('previsão do tempo: adiciona, troca de cidade e remove', async ({ page }) => {
  await abrirInicio(page);
  let janela = await organizar(page);
  await janela.getByRole('button', { name: 'Tempo', exact: true }).click();
  await janela.getByLabel('Nome da cidade').fill('Curitiba');
  await janela.getByRole('button', { name: 'Buscar' }).click();
  await janela.getByRole('button', { name: 'Curitiba Paraná, Brasil' }).click();
  await expect(janela.getByText('Tempo em Curitiba')).toBeVisible();
  await fechar(janela);

  const curitiba = page.getByRole('region', { name: 'Tempo em Curitiba' });
  await expect(curitiba.getByText('18°', { exact: true })).toBeVisible();
  await expect(curitiba.getByText('Umidade 72%')).toBeVisible();
  await expect(curitiba.getByRole('listitem')).toHaveCount(4);
  await expect(curitiba.getByRole('link', { name: /Open-Meteo/ })).toBeVisible();

  await curitiba.getByRole('button', { name: 'Curitiba' }).click();
  const troca = page.getByRole('dialog', { name: 'Trocar de cidade' });
  await troca.getByLabel('Nome da cidade').fill('Recife');
  await troca.getByRole('button', { name: 'Buscar' }).click();
  await troca.getByRole('button', { name: /^Recife/ }).click();
  const recife = page.getByRole('region', { name: 'Tempo em Recife' });
  await expect(recife.getByText('29°', { exact: true })).toBeVisible();

  janela = await organizar(page);
  await janela.getByRole('button', { name: 'Remover Tempo em Recife' }).click();
  await fechar(janela);
  await expect(recife).toBeHidden();
});

test('bloco de notas: salva sozinho, continua ao recarregar e confirma antes de apagar', async ({ page }) => {
  await abrirInicio(page);
  let janela = await organizar(page);
  await janela.getByRole('button', { name: 'Bloco de notas', exact: true }).click();
  await expect(janela.getByRole('button', { name: 'Remover Bloco de notas' })).toBeVisible();
  await fechar(janela);

  await page.getByLabel('Título da nota').fill('Compras');
  await page.getByLabel('Texto da nota').fill('café e pão');
  await expect(page.getByRole('region', { name: 'Compras' }).getByRole('status')).toHaveText('Salvo');

  await page.reload();
  await expect(page.getByLabel('Título da nota')).toHaveValue('Compras');
  await expect(page.getByLabel('Texto da nota')).toHaveValue('café e pão');

  janela = await organizar(page);
  await janela.getByRole('button', { name: 'Remover Compras' }).click();
  await expect(janela.getByRole('alert')).toContainText('O texto desta nota será apagado');
  await janela.getByRole('button', { name: 'Apagar a nota' }).click();
  await fechar(janela);
  await expect(page.getByLabel('Texto da nota')).toBeHidden();
});
