import { expect, test } from '@playwright/test';
import { APP, NTFY, PAINEL, TOKEN_TELEGRAM } from '../servidor/config.js';
import { noServidor } from '../servidor/docker.js';
import { abrirAjustes, abrirInicio, avisos, irPara } from './apoio.js';

test.afterAll(() => noServidor('docker', 'start', APP.id));

const canal = (page, nome) => page.locator('section').filter({ has: page.getByRole('heading', { name: nome, level: 4 }) }).last();

test('salva e testa os canais ntfy e Telegram, e mostra a falha', async ({ page }) => {
  await abrirAjustes(page, 'Notificações');
  const ntfy = canal(page, 'ntfy');
  await ntfy.getByLabel('Ligado').check();
  await ntfy.getByLabel('Servidor').fill(NTFY);
  await ntfy.getByLabel('Tópico').fill('com espaço');
  await ntfy.getByRole('button', { name: 'Salvar' }).click();
  await expect(page.getByRole('alert')).toContainText('Tópico do ntfy');
  await ntfy.getByLabel('Tópico').fill('verticelab-teste');
  await ntfy.getByRole('button', { name: 'Salvar' }).click();
  await expect(page.getByText('Canal ntfy salvo.')).toBeVisible();
  const antes = avisos('ntfy').length;
  await ntfy.getByRole('button', { name: 'Testar' }).click();
  await expect(page.getByText('Teste enviado pelo canal ntfy.')).toBeVisible();
  expect(avisos('ntfy').length).toBe(antes + 1);

  const telegram = canal(page, 'Telegram');
  await telegram.getByLabel('Chat ID').fill('123');
  await telegram.getByLabel('Token do bot').fill('errado');
  await telegram.getByRole('button', { name: 'Salvar' }).click();
  await expect(page.getByText('Canal Telegram salvo.')).toBeVisible();
  await telegram.getByRole('button', { name: 'Testar' }).click();
  await expect(page.getByRole('alert')).toContainText('Telegram respondeu HTTP 401');
  await telegram.getByLabel('Token do bot').fill(TOKEN_TELEGRAM);
  await telegram.getByRole('button', { name: 'Salvar' }).click();
  await expect(page.getByText('Canal Telegram salvo.')).toBeVisible();
  await telegram.getByRole('button', { name: 'Testar' }).click();
  await expect(page.getByText('Teste enviado pelo canal Telegram.')).toBeVisible();
  expect(avisos('telegram').length).toBeGreaterThan(0);
});

test('avisa quando um app para, registra o alerta e respeita o silêncio', async ({ page }) => {
  test.setTimeout(240_000);
  await abrirAjustes(page, 'Notificações');
  const canalLigado = { enabled: true, server: NTFY, topic: 'verticelab-teste' };
  expect((await page.request.put('/api/notifications/channels/ntfy', { headers: { Origin: PAINEL }, data: canalLigado })).ok()).toBe(true);
  await page.getByLabel(/^Esperar antes de avisar/).fill('0');
  await page.getByRole('button', { name: 'Salvar regras' }).click();
  await expect(page.getByText('Regras de alerta salvas.')).toBeVisible();

  await test.step('o app para, e o aviso chega ao ntfy e ao painel', async () => {
    const antes = avisos('ntfy').length;
    noServidor('docker', 'stop', '-t', '1', APP.id);
    await expect(async () => expect(avisos('ntfy').slice(antes).join('\n')).toContain(APP.id)).toPass({ timeout: 75_000, intervals: [2000] });
    await abrirInicio(page);
    await page.getByRole('button', { name: 'Notificações' }).click();
    const lista = page.getByRole('region', { name: 'Notificações' });
    await expect(lista.getByText(new RegExp(`${APP.id}.*parado`)).first()).toBeVisible();
    await lista.getByRole('button', { name: 'Fechar notificações' }).click();
    await irPara(page, 'Operação');
    await expect(page.getByText(/^\d+ alertas? ativos?$/)).toBeVisible();
  });

  await test.step('silenciado, o app sai dos alertas', async () => {
    await abrirAjustes(page, 'Notificações');
    await page.getByLabel('App a silenciar').selectOption(APP.id);
    await page.getByRole('button', { name: 'Silenciar', exact: true }).click();
    await expect(page.getByText(`${APP.id} silenciado.`)).toBeVisible();
    await expect(async () => {
      const { alerts } = await (await page.request.get('/api/alerts')).json();
      expect(alerts.filter((a) => a.app === APP.id)).toEqual([]);
    }).toPass({ timeout: 60_000, intervals: [2000] });
    await page.getByRole('button', { name: 'Voltar a avisar' }).click();
    await expect(page.getByText(`${APP.id} volta a avisar.`)).toBeVisible();
  });

  await test.step('o Histórico guarda o alerta', async () => {
    noServidor('docker', 'start', APP.id);
    await irPara(page, 'Histórico');
    const alertas = page.locator('section').filter({ has: page.getByRole('heading', { name: 'Alertas', level: 2 }) }).last();
    await expect(alertas.getByRole('listitem').filter({ hasText: APP.id }).first()).toContainText('avisado');
  });
});

test('exclui um alerta do histórico e lembra o tamanho da lista', async ({ page }) => {
  await abrirInicio(page);
  await irPara(page, 'Histórico');
  const alertas = page.locator('section').filter({ has: page.getByRole('heading', { name: 'Alertas', level: 2 }) }).last();
  const itens = alertas.getByRole('listitem').filter({ hasText: APP.id });
  await expect(itens.first()).toBeVisible();
  const antes = await itens.count();

  await itens.first().getByRole('button', { name: /^Excluir / }).click();
  await expect(async () => expect(await itens.count()).toBe(antes - 1)).toPass({ timeout: 15_000 });

  await alertas.getByLabel('Mostrar').selectOption('20');
  await page.reload();
  await irPara(page, 'Histórico');
  const lista = page.locator('section').filter({ has: page.getByRole('heading', { name: 'Alertas', level: 2 }) }).last();
  await expect(lista.getByLabel('Mostrar')).toHaveValue('20');
});
