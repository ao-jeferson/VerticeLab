// Passos comuns aos fluxos. As telas são usadas como uma pessoa usaria: por texto e papel, sem classes de CSS.
import { expect } from '@playwright/test';
import { APP } from '../servidor/config.js';

export async function entrar(page, usuario, senha) {
  await page.getByLabel('Usuário', { exact: true }).fill(usuario);
  await page.getByLabel('Senha', { exact: true }).fill(senha);
  await page.getByRole('button', { name: 'Entrar no painel' }).click();
}

export async function abrirInicio(page) {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Início', level: 1 })).toBeVisible();
}

export const irPara = (page, tela) => page.getByRole('navigation').getByRole('button', { name: tela }).click();

// Painel lateral do app de teste, a partir do cartão dele no Início.
export async function abrirPainelDoApp(page) {
  await abrirInicio(page);
  await page.getByRole('button', { name: `Detalhes e controles de ${APP.nome}` }).click();
  const painel = page.getByRole('dialog', { name: `App ${APP.nome}` });
  await expect(painel).toBeVisible();
  return painel;
}

export async function abrirBusca(page) {
  await page.keyboard.press('Control+k');
  const busca = page.getByRole('dialog', { name: 'Busca' });
  await expect(busca).toBeVisible();
  return busca;
}

// O app responde alguns segundos depois de o container iniciar.
export const esperarApp = (request) =>
  expect(async () => expect((await request.get(APP.url)).ok()).toBe(true)).toPass({ timeout: 60_000 });
