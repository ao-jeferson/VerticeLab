import { expect, test } from '@playwright/test';
import { NTFY } from '../servidor/config.js';
import { abrirAjustes, abrirInicio, avisos, entrar, irPara } from './apoio.js';

const USUARIO = 'convidado';
const SENHA = 'senha-convidado-1';

test('cria um usuário comum, que não vê nem altera o que é do administrador, e o remove', async ({ page, browser }) => {
  await abrirAjustes(page, 'Usuários');
  await page.getByPlaceholder('Nome de usuário').fill(USUARIO);
  await page.getByPlaceholder(/^Senha/).fill(SENHA);
  await page.getByRole('button', { name: 'Adicionar usuário' }).click();
  await expect(page.getByText(USUARIO, { exact: true })).toBeVisible();

  const contexto = await browser.newContext({ storageState: undefined });
  const dele = await contexto.newPage();
  await test.step('o usuário comum entra e só vê as telas dele', async () => {
    await dele.goto('/');
    await entrar(dele, USUARIO, SENHA);
    await expect(dele.getByRole('heading', { name: 'Início', level: 1 })).toBeVisible();
    const menu = dele.getByRole('navigation');
    await expect(menu.getByRole('button', { name: 'Operação' })).toBeVisible();
    await expect(menu.getByRole('button', { name: 'Loja' })).toHaveCount(0);
    await expect(menu.getByRole('button', { name: 'Arquivos' })).toHaveCount(0);
    await irPara(dele, 'Configurações');
    const secoes = dele.getByRole('navigation', { name: 'Configurações' });
    await expect(secoes.getByRole('button', { name: 'Geral' })).toBeVisible();
    for (const nome of ['Usuários', 'Backup', 'Variáveis', 'Administração']) await expect(secoes.getByRole('button', { name: nome })).toHaveCount(0);
  });

  await test.step('a API também recusa', async () => {
    const api = contexto.request;
    const origem = { headers: { Origin: new URL(dele.url()).origin } };
    for (const rota of ['/api/env', '/api/host/admin', '/api/files/roots', '/api/notifications/channels']) {
      expect((await api.get(rota)).status(), rota).toBe(403);
    }
    expect((await api.post('/api/users', { ...origem, data: { username: 'x', password: 'xxxx', role: 'admin' } })).status()).toBe(403);
    expect((await api.post('/api/setup/reset', { ...origem, data: { confirm: 'RESETAR' } })).status()).toBe(403);
  });

  await test.step('removido, perde o acesso', async () => {
    await page.getByRole('button', { name: 'Remover' }).click();
    await expect(page.getByText(USUARIO, { exact: true })).toBeHidden();
    await dele.reload();
    await expect(dele.getByRole('button', { name: 'Entrar no painel' })).toBeVisible();
  });
  await contexto.close();
});

test('recupera a senha com o código enviado pelo ntfy', async ({ page, browser }) => {
  await abrirInicio(page);
  const origem = { headers: { Origin: new URL(page.url()).origin } };
  const api = page.request;
  expect((await api.post('/api/users', { ...origem, data: { username: USUARIO, password: SENHA, role: 'user' } })).ok()).toBe(true);
  expect((await api.put('/api/notifications/channels/ntfy', { ...origem, data: { enabled: true, server: NTFY, topic: 'verticelab-teste' } })).ok()).toBe(true);
  const contexto = await browser.newContext({ storageState: undefined });
  try {
    const dele = await contexto.newPage();
    await dele.goto('/');
    await dele.getByRole('button', { name: 'Esqueceu?' }).click();
    await dele.getByLabel('Usuário').fill(USUARIO);
    await dele.getByRole('button', { name: 'Enviar código' }).click();
    await expect(dele.getByLabel('Código')).toBeVisible();
    const codigo = avisos('ntfy').findLast((a) => a.includes(`para ${USUARIO}`)).match(/: (\d{6})/)[1];
    const redefinir = async (valor) => {
      await dele.getByLabel('Código').fill(valor);
      await dele.getByLabel('Nova senha', { exact: true }).fill('outra-senha-1');
      await dele.getByLabel('Confirmar nova senha').fill('outra-senha-1');
      await dele.getByRole('button', { name: 'Redefinir senha' }).click();
    };
    await redefinir(codigo === '000000' ? '111111' : '000000');
    await expect(dele.getByRole('alert')).toBeVisible();
    await redefinir(codigo);
    await expect(dele.getByText('Senha redefinida. Entre com a nova senha.')).toBeVisible();
    await dele.getByRole('button', { name: 'Voltar ao login' }).click();
    await entrar(dele, USUARIO, SENHA);
    await expect(dele.getByRole('alert')).toContainText('Usuário ou senha inválidos');
    await entrar(dele, USUARIO, 'outra-senha-1');
    await expect(dele.getByRole('heading', { name: 'Início', level: 1 })).toBeVisible();
  } finally {
    await contexto.close();
    await api.put('/api/notifications/channels/ntfy', { ...origem, data: { enabled: false } });
    await api.delete(`/api/users/${USUARIO}`, origem);
  }
});

test('encerra a sessão', async ({ browser, page }) => {
  // Em outro contexto, com outra sessão: a que os testes usam continua valendo.
  await abrirInicio(page);
  const origem = { headers: { Origin: new URL(page.url()).origin } };
  await page.request.post('/api/users', { ...origem, data: { username: USUARIO, password: SENHA, role: 'user' } });
  const contexto = await browser.newContext({ storageState: undefined });
  const dele = await contexto.newPage();
  await dele.goto('/');
  await entrar(dele, USUARIO, SENHA);
  await dele.getByRole('button', { name: 'Abrir sessão e usuários' }).click();
  await dele.getByRole('button', { name: 'Encerrar sessão' }).click();
  await expect(dele.getByRole('button', { name: 'Entrar no painel' })).toBeVisible();
  expect((await contexto.request.get('/api/containers')).status()).toBe(401);
  await contexto.close();
  await page.request.delete(`/api/users/${USUARIO}`, origem);
});
