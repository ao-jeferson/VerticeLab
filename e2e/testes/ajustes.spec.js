import { expect, test } from '@playwright/test';
import { ADMIN, APP } from '../servidor/config.js';
import { noServidor } from '../servidor/docker.js';
import { abrirAjustes, abrirInicio, irPara } from './apoio.js';

const noEnv = (chave) => noServidor('sh', '-c', `sed -n 's/^${chave}=//p' /opt/VerticeLab/infra/.env`).replace(/^['"]|['"]$/g, '');

test('altera uma variável, esconde os segredos e volta à versão anterior', async ({ page }) => {
  await abrirAjustes(page, 'Domínio e chaves');
  const campo = page.getByLabel('GIT_USER_NAME');
  const original = noEnv('GIT_USER_NAME');
  await expect(campo).toHaveValue(original);
  const segredo = page.getByLabel('VERTICELAB_PG_PASSWORD');
  await expect(segredo).toHaveValue('');
  await expect(segredo).toHaveAttribute('placeholder', 'Salvo. Vazio mantém.');

  await campo.fill('Nome de teste');
  await campo.locator('..').getByRole('button', { name: 'Salvar' }).click();
  await expect(page.getByText('GIT_USER_NAME salva.')).toBeVisible();
  expect(noEnv('GIT_USER_NAME')).toBe('Nome de teste');
  await page.getByRole('button', { name: 'Voltar', exact: true }).click();
  await expect(page.getByText('Versão aplicada no infra/.env.')).toBeVisible();
  await expect(campo).toHaveValue(original);
  expect(noEnv('GIT_USER_NAME')).toBe(original);
});

test('recriar um serviço pede a senha', async ({ page }) => {
  await abrirAjustes(page, 'Domínio e chaves');
  await page.getByLabel('Serviço', { exact: true }).selectOption('verticelab-kopia');
  const recriar = page.getByRole('button', { name: /Limpeza/ });
  const id = () => noServidor('docker', 'inspect', '-f', '{{.Id}}', 'verticelab-kopia');
  const antes = id();
  await page.getByLabel('Senha do administrador').fill('senha-errada');
  await recriar.click();
  await expect(page.getByRole('alert')).toHaveText('Senha incorreta.');
  expect(id()).toBe(antes);
  await page.getByLabel('Senha do administrador').fill(ADMIN.senha);
  await recriar.click();
  await expect(page.getByRole('status').filter({ hasText: /kopia/i })).toBeVisible({ timeout: 60_000 });
  await expect(async () => expect(id()).not.toBe(antes)).toPass({ timeout: 30_000 });
});

test('oculta e mostra um app, e cria um grupo', async ({ page }) => {
  await abrirAjustes(page, 'Serviços');
  const linha = () => page.locator('.item-row').filter({ hasText: `Container` }).filter({ has: page.getByText(APP.id, { exact: true }) }).first();
  await linha().getByRole('button', { name: 'Ocultar' }).click();
  await abrirInicio(page);
  await expect(page.getByRole('button', { name: 'Novo atalho' })).toBeVisible();
  await expect(page.getByRole('link', { name: APP.nome })).toBeHidden();
  await abrirAjustes(page, 'Serviços');
  await linha().getByRole('button', { name: 'Mostrar' }).click();
  await linha().getByPlaceholder('Grupo').fill('notas');
  await linha().getByRole('button', { name: 'Agrupar' }).click();
  await page.getByRole('button', { name: 'Criar grupo notas' }).click();
  await expect(page.getByText(/^Grupo notas criado na rede .* com 1 container/)).toBeVisible();
  await abrirInicio(page);
  await expect(page.getByRole('link', { name: APP.nome })).toBeVisible();
});

test('agenda de backup em todos os apps e destino recusado', async ({ page }) => {
  await abrirAjustes(page, 'Backup');
  await page.getByRole('button', { name: /^Todo dia.*em todos|^Diário.*em todos/i }).click();
  await expect(page.getByRole('status')).toContainText('Agenda ligada em todos os apps.');
  await expect(page.getByText(/^(\d+) de \1 apps com agenda\./)).toBeVisible();
  await page.getByRole('button', { name: 'Desligar em todos' }).click();
  await expect(page.getByRole('status')).toContainText('Agenda desligada em todos os apps.');
  await page.getByLabel('Pasta de destino no servidor').fill('/etc/x');
  await page.getByRole('button', { name: 'Salvar', exact: true }).click();
  await expect(page.getByRole('alert')).toBeVisible();
  await irPara(page, 'Início');
});
