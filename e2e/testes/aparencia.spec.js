import { expect, test } from '@playwright/test';
import { abrirAjustes, abrirInicio, irPara } from './apoio.js';

// Um pixel vermelho.
const IMAGEM = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4z8AAAAMBAQDJ/pLvAAAAAElFTkSuQmCC', 'base64');
const corDoTexto = (page) => page.getByRole('heading', { level: 1 }).evaluate((e) => getComputedStyle(e).color);

test('troca o tema, a cor e a imagem de fundo, e mantém ao recarregar', async ({ page }) => {
  await abrirInicio(page);
  await irPara(page, 'Aparência');
  const claro = page.getByRole('button', { name: /^Claro/ });
  const escuro = page.getByRole('button', { name: /^Escuro/ });
  await claro.click();
  await expect(claro).toHaveClass(/selected/);
  const textoClaro = await corDoTexto(page);
  await escuro.click();
  await expect(escuro).toHaveClass(/selected/);
  await expect.poll(() => corDoTexto(page)).not.toBe(textoClaro);
  await page.getByRole('button', { name: 'Violeta' }).click();

  await page.getByLabel('Escolher imagem de fundo').setInputFiles({ name: 'fundo.png', mimeType: 'image/png', buffer: IMAGEM });
  const remover = page.getByRole('button', { name: 'Remover fundo' });
  await expect(remover).toBeVisible();
  const enviada = page.getByRole('button', { name: /^fundo/ });
  await expect(enviada).toHaveClass(/selected/);

  await page.reload();
  await irPara(page, 'Aparência');
  await expect(escuro).toHaveClass(/selected/);
  await expect(page.getByRole('button', { name: 'Violeta' })).toHaveClass(/selected/);
  await expect(enviada).toHaveClass(/selected/);

  await remover.click();
  await expect(remover).toHaveText(/Confirmar/);
  await remover.click();
  await expect(remover).toBeHidden();
});

test('recusa um arquivo que não é imagem', async ({ page }) => {
  await abrirInicio(page);
  await irPara(page, 'Aparência');
  await page.getByLabel('Escolher imagem de fundo').setInputFiles({ name: 'texto.png', mimeType: 'image/png', buffer: Buffer.from('não é imagem') });
  await expect(page.getByRole('alert')).toBeVisible();
});

test('troca o idioma da conta e volta', async ({ page }) => {
  await abrirAjustes(page, 'Conta e idioma');
  await page.getByRole('combobox').selectOption('en');
  try {
    await expect(page.getByRole('heading', { name: 'Settings', level: 1 })).toBeVisible();
    await expect(page.getByRole('navigation').getByRole('button', { name: 'Store' })).toBeVisible();
  } finally {
    await page.getByRole('combobox').selectOption('pt-BR');
  }
  await expect(page.getByRole('heading', { name: 'Configurações', level: 1 })).toBeVisible();
});

test('a tela de componentes abre', async ({ page }) => {
  await abrirInicio(page);
  await irPara(page, 'UI Kit');
  await expect(page.getByRole('main').getByRole('heading', { level: 1 })).toBeVisible();
});
