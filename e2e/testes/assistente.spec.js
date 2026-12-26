import { expect, test } from '@playwright/test';
import { ADMIN, REPOSITORIO, SESSAO, TOKEN, TOKEN_SO_LEITURA } from '../servidor/config.js';
import { entrar } from './apoio.js';

test('primeira instalação, só com o IP, até entrar no painel', async ({ page }) => {
  test.setTimeout(240_000);
  await page.goto('/');

  await test.step('cria o administrador', async () => {
    await expect(page.getByRole('heading', { name: 'Administrador' })).toBeVisible();
    await page.getByLabel('Usuário').fill(ADMIN.usuario);
    await page.getByLabel('Senha', { exact: true }).fill(ADMIN.senha);
    await page.getByLabel('Confirmar senha').fill('outra');
    await page.getByRole('button', { name: 'Criar administrador' }).click();
    await expect(page.getByRole('alert')).toHaveText('As senhas não conferem.');
    await page.getByLabel('Confirmar senha').fill(ADMIN.senha);
    await page.getByRole('button', { name: 'Criar administrador' }).click();
  });

  await test.step('segue sem domínio', async () => {
    await expect(page.getByRole('heading', { name: 'Acesso' })).toBeVisible();
    await expect(page.getByText('203.0.113.10')).toBeVisible();
    await page.getByRole('button', { name: 'Continuar sem domínio, só com o IP' }).click();
  });

  await test.step('informa o repositório', async () => {
    await expect(page.getByRole('heading', { name: 'Repositório' })).toBeVisible();
    await page.getByLabel('URL do repositório').fill(REPOSITORIO);
    await page.getByRole('button', { name: 'Salvar repositório' }).click();
  });

  await test.step('volta às etapas anteriores e não perde o que foi salvo', async () => {
    await expect(page.getByRole('heading', { name: 'Token' })).toBeVisible();
    await page.getByRole('button', { name: 'Voltar' }).click();
    await expect(page.getByLabel('URL do repositório')).toHaveValue(REPOSITORIO);
    await page.getByLabel('Branch').fill('descartada');
    await page.getByRole('button', { name: 'Administrador', exact: true }).click();
    await expect(page.getByLabel('Usuário')).toHaveValue(ADMIN.usuario);
    await page.getByRole('button', { name: 'Manter como está' }).click();
    await expect(page.getByRole('heading', { name: 'Acesso' })).toBeVisible();
    await page.getByRole('button', { name: 'Repositório', exact: true }).click();
    await expect(page.getByLabel('Branch')).toHaveValue('main');
    await page.getByRole('button', { name: 'Salvar repositório' }).click();
  });

  await test.step('recusa um token que não grava e aceita o que grava', async () => {
    await expect(page.getByRole('heading', { name: 'Token' })).toBeVisible();
    await page.getByLabel('Token').fill(TOKEN_SO_LEITURA);
    await page.getByRole('button', { name: 'Salvar token' }).click();
    await expect(page.getByRole('alert')).toContainText('não pode publicar apps');
    await page.getByLabel('Token').fill(TOKEN);
    await page.getByRole('button', { name: 'Salvar token' }).click();
  });

  await test.step('retoma de onde parou ao recarregar a página', async () => {
    await expect(page.getByRole('heading', { name: 'Concluir' })).toBeVisible();
    await page.reload();
    await expect(page.getByRole('heading', { name: 'Concluir' })).toBeVisible();
    await expect(page.getByText('Token do GitHub: salvo')).toBeVisible();
    await expect(page.getByText(`Repositório: ${REPOSITORIO} (main)`)).toBeVisible();
  });

  await test.step('conclui, mostra o andamento e volta no login', async () => {
    await page.getByRole('button', { name: 'Concluir configuração' }).click();
    await expect(page.getByText('Agente do Komodo')).toBeVisible();
    await expect(page.getByRole('button', { name: 'Entrar no painel' })).toBeVisible({ timeout: 180_000 });
  });

  await test.step('recusa a senha errada e entra com a certa', async () => {
    await entrar(page, ADMIN.usuario, 'senha-errada');
    await expect(page.getByRole('alert')).toContainText('Usuário ou senha inválidos');
    await entrar(page, ADMIN.usuario, ADMIN.senha);
    await expect(page.getByRole('heading', { name: 'Início', level: 1 })).toBeVisible();
  });

  await page.context().storageState({ path: SESSAO });
});
