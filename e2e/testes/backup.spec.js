import { expect, test } from '@playwright/test';
import { ADMIN, APP } from '../servidor/config.js';
import { abrirPainelDoApp, esperarApp } from './apoio.js';

const NOTA = 'Receita de teste';

test('faz backup de um app e restaura os dados', async ({ page, request }) => {
  test.setTimeout(420_000);
  const nota = `${APP.url}/api/notes/${encodeURIComponent(NOTA)}`;
  const depoisDoBackup = `${APP.url}/api/notes/Depois`;

  await test.step('grava uma nota no app', async () => {
    await esperarApp(request);
    expect((await request.post(`${APP.url}/api/notes`, { data: { title: NOTA, content: 'texto original' } })).ok()).toBe(true);
  });

  const painel = await abrirPainelDoApp(page);
  await painel.getByRole('tab', { name: 'Backup' }).click();

  await test.step('faz o backup', async () => {
    await expect(painel.getByText('Nunca feito')).toBeVisible();
    await painel.getByRole('button', { name: 'Fazer backup agora' }).click();
    // O Flatnotes grava também dentro do container, e o painel precisa avisar que isso ficou de fora.
    await expect(painel.getByText('Com aviso', { exact: true })).toBeVisible({ timeout: 150_000 });
    await expect(painel.getByText(/^Feito por você/)).toHaveCount(1);
  });

  await test.step('altera os dados depois do backup', async () => {
    await esperarApp(request);
    expect((await request.delete(nota)).ok()).toBe(true);
    expect((await request.get(nota)).status()).toBe(404);
    expect((await request.post(`${APP.url}/api/notes`, { data: { title: 'Depois', content: 'x' } })).ok()).toBe(true);
  });

  await test.step('restaurar pede a senha e recusa a errada', async () => {
    await painel.getByRole('button', { name: /^Restaurar a cópia de/ }).click();
    const confirmacao = page.getByRole('dialog', { name: `Restaurar ${APP.id}` });
    await confirmacao.getByLabel('Sua senha').fill('senha-errada');
    await confirmacao.getByRole('button', { name: 'Restaurar' }).click();
    await expect(confirmacao.getByRole('alert')).toBeVisible();
    await confirmacao.getByLabel('Sua senha').fill(ADMIN.senha);
    await confirmacao.getByRole('button', { name: 'Restaurar' }).click();
    await expect(confirmacao).toBeHidden();
  });

  await test.step('os dados voltam ao que eram no backup', async () => {
    await expect(painel.getByText(/^Dados de .* restaurados em/)).toBeVisible({ timeout: 150_000 });
    await expect(painel.getByText(/^Antes de restaurar/)).toHaveCount(1);
    await esperarApp(request);
    expect((await (await request.get(nota)).json()).content).toBe('texto original');
    expect((await request.get(depoisDoBackup)).status()).toBe(404);
  });
});
