import { expect, test } from '@playwright/test';
import { APP } from '../servidor/config.js';
import { noServidor } from '../servidor/docker.js';
import { abrirInicio, abrirPainelDoApp, esperarApp } from './apoio.js';

const estado = () => noServidor('docker', 'inspect', '-f', '{{.State.Status}}', APP.id);

// Uma falha no meio não deixa o app parado para os outros testes.
test.afterAll(() => noServidor('docker', 'start', APP.id));

test('abre o app pelo cartão do Início', async ({ page, request }) => {
  await esperarApp(request);
  await abrirInicio(page);
  const [aba] = await Promise.all([
    page.waitForEvent('popup'),
    page.getByRole('link', { name: APP.nome }).click(),
  ]);
  await expect(aba).toHaveURL(new RegExp(`^${APP.url}/`));
  await expect(aba).toHaveTitle(/flatnotes/i);
});

test('abre, para e inicia o app pelo painel dele', async ({ page, request }) => {
  await esperarApp(request);
  const painel = await abrirPainelDoApp(page);
  await expect(painel.getByRole('link', { name: 'Abrir', exact: true })).toHaveAttribute('href', APP.url);
  await expect(painel.getByText('1 de 1 rodando')).toBeVisible();

  const botao = (nome) => painel.getByRole('button', { name: nome, exact: true });
  await botao('Parar').click();
  await expect(botao('Iniciar')).toBeVisible({ timeout: 40_000 });
  await expect(painel.getByRole('link', { name: 'Abrir', exact: true })).toBeHidden();
  expect(estado()).toBe('exited');

  await botao('Iniciar').click();
  await expect(botao('Reiniciar')).toBeVisible({ timeout: 40_000 });
  await expect(painel.getByRole('link', { name: 'Abrir', exact: true })).toBeVisible();
  expect(estado()).toBe('running');
  await esperarApp(request);
});
