import { expect, test } from '@playwright/test';
import { ADMIN, SENHA_NOVA } from '../servidor/config.js';
import { noServidor } from '../servidor/docker.js';
import { abrirInicio, entrar } from './apoio.js';

// Código HTTP que cada serviço devolve para o usuário admin com esta senha, visto da rede dos serviços.
const CONSULTA = `
import sys, httpx
senha = sys.argv[1]
komodo = httpx.post("http://verticelab-komodo-core:9120/auth/LoginLocalUser", json={"username": "admin", "password": senha})
kopia = httpx.get("http://verticelab-kopia:51515/api/v1/repo/status", auth=("admin", senha))
print(komodo.status_code, kopia.status_code)
`;
const servicos = (senha) => noServidor('docker', 'exec', 'verticelab-ui', 'python', '-c', CONSULTA, senha);

test('troca a senha, encerra as outras sessões e leva a senha ao Komodo e ao Kopia', async ({ page, browser }) => {
  test.setTimeout(120_000);
  await page.goto('/');
  await entrar(page, ADMIN.usuario, ADMIN.senha);
  await expect(page.getByRole('heading', { name: 'Início', level: 1 })).toBeVisible();
  const outro = await (await browser.newContext()).newPage();
  await outro.goto('/');
  await entrar(outro, ADMIN.usuario, ADMIN.senha);
  await expect(outro.getByRole('heading', { name: 'Início', level: 1 })).toBeVisible();
  await expect(async () => expect(servicos(ADMIN.senha)).toBe('200 200')).toPass({ timeout: 30_000 });

  await page.getByRole('button', { name: 'Abrir sessão e usuários' }).click();
  await page.getByRole('button', { name: 'Trocar senha' }).click();
  const salvar = page.getByRole('button', { name: 'Salvar nova senha' });

  await test.step('recusa a senha atual errada e a confirmação diferente', async () => {
    await page.getByLabel('Senha atual').fill('senha-errada');
    await page.getByLabel('Nova senha', { exact: true }).fill(SENHA_NOVA);
    await page.getByLabel('Confirmar nova senha').fill('diferente');
    await salvar.click();
    await expect(page.getByRole('alert')).toHaveText('As senhas não conferem.');
    await page.getByLabel('Confirmar nova senha').fill(SENHA_NOVA);
    await salvar.click();
    await expect(page.getByRole('alert')).toHaveText('Senha atual incorreta.');
  });

  await test.step('troca a senha', async () => {
    await page.getByLabel('Senha atual').fill(ADMIN.senha);
    await salvar.click();
    await expect(page.getByText('Senha alterada com sucesso. Outras sessões foram encerradas.', { exact: true })).toBeVisible({ timeout: 60_000 });
  });

  await test.step('a sessão atual continua e a outra cai no login', async () => {
    await abrirInicio(page);
    await outro.reload();
    await expect(outro.getByRole('button', { name: 'Entrar no painel' })).toBeVisible();
  });

  await test.step('só a senha nova entra', async () => {
    await entrar(outro, ADMIN.usuario, ADMIN.senha);
    await expect(outro.getByRole('alert')).toContainText('Usuário ou senha inválidos');
    await entrar(outro, ADMIN.usuario, SENHA_NOVA);
    await expect(outro.getByRole('heading', { name: 'Início', level: 1 })).toBeVisible();
    await expect(async () => expect(servicos(SENHA_NOVA)).toBe('200 200')).toPass({ timeout: 30_000 });
    expect(servicos(ADMIN.senha)).toBe('401 401');
  });
});
