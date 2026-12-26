import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { ADMIN } from '../servidor/config.js';
import { noServidor } from '../servidor/docker.js';
import { abrirInicio, irPara } from './apoio.js';

const PASTA = '/srv/arquivos-e2e';
const ler = (nome) => noServidor('cat', `${PASTA}/${nome}`);

test.beforeAll(() => {
  noServidor('sh', '-ec', `rm -rf ${PASTA} && mkdir -p ${PASTA} && cd ${PASTA} && echo segredo > .env && ln -s /etc/passwd atalho`);
});

async function abrirPasta(page) {
  await abrirInicio(page);
  await irPara(page, 'Arquivos');
  await page.getByRole('group', { name: 'Pastas liberadas' }).getByRole('button', { name: PASTA }).click();
  await expect(page.getByRole('navigation', { name: 'Caminho' })).toContainText('arquivos-e2e');
}
const janela = (page, nome) => page.getByRole('dialog', { name: nome, exact: true });

test('libera uma pasta, só com a senha e só onde é permitido', async ({ page }) => {
  await abrirInicio(page);
  await irPara(page, 'Arquivos');
  await page.getByRole('button', { name: 'Pastas liberadas' }).click();
  const pastas = janela(page, 'Pastas liberadas');
  const tentar = async (pasta, senha) => {
    await pastas.getByLabel(/^Liberar outra pasta/).fill(pasta);
    await pastas.getByLabel('Sua senha').fill(senha);
    await pastas.getByRole('button', { name: 'Salvar' }).click();
  };
  await tentar('/etc', ADMIN.senha);
  await expect(pastas.getByRole('alert')).toBeVisible();
  await tentar(PASTA, 'senha-errada');
  await expect(pastas.getByRole('alert')).toContainText(/senha/i);
  await tentar(PASTA, ADMIN.senha);
  await expect(pastas).toBeHidden();
  await expect(page.getByRole('button', { name: PASTA })).toBeVisible();
});

test('protege segredos e links', async ({ page }) => {
  await abrirPasta(page);
  await expect(page.getByRole('button', { name: /^\.env/ })).toBeDisabled();
  await expect(page.getByRole('button', { name: /^atalho/ })).toBeDisabled();
});

test('cria, edita, percebe a mudança de outra pessoa, renomeia e apaga', async ({ page }) => {
  await abrirPasta(page);

  await test.step('cria e edita um arquivo', async () => {
    await page.getByRole('button', { name: 'Novo arquivo' }).click();
    await janela(page, 'Novo arquivo').getByLabel(/^Nome/).fill('nota.txt');
    await janela(page, 'Novo arquivo').getByRole('button', { name: 'Criar' }).click();
    await expect(page.getByText('Arquivo nota.txt criado.')).toBeVisible();
    await page.getByRole('button', { name: /^nota\.txt/ }).click();
    const editor = janela(page, 'nota.txt');
    await editor.getByLabel('Conteúdo de nota.txt').fill('olá');
    await editor.getByRole('button', { name: 'Salvar' }).click();
    await expect(editor.getByRole('status')).toContainText('Arquivo salvo.');
    expect(ler('nota.txt')).toBe('olá');

    noServidor('sh', '-c', `echo outra > ${PASTA}/nota.txt`);
    await editor.getByLabel('Conteúdo de nota.txt').fill('minha');
    await editor.getByRole('button', { name: 'Salvar' }).click();
    await expect(editor.getByRole('alert')).toContainText('O arquivo mudou no servidor');
    expect(ler('nota.txt')).toBe('outra');
    await editor.getByRole('button', { name: 'Salvar por cima' }).click();
    await expect(editor.getByRole('status')).toContainText('Arquivo salvo.');
    expect(ler('nota.txt')).toBe('minha');
  });

  await test.step('avisa antes de descartar o texto', async () => {
    const editor = janela(page, 'nota.txt');
    await editor.getByLabel('Conteúdo de nota.txt').fill('perdida');
    await editor.getByRole('button', { name: 'Fechar' }).last().click();
    await expect(editor.getByRole('alert')).toContainText('Há alterações não salvas.');
    await editor.getByRole('button', { name: 'Descartar e fechar' }).click();
    await expect(editor).toBeHidden();
    expect(ler('nota.txt')).toBe('minha');
  });

  await test.step('renomeia, baixa e apaga', async () => {
    await page.getByRole('button', { name: 'Ações de nota.txt' }).click();
    await page.getByRole('button', { name: 'Renomear' }).click();
    await page.getByLabel(/^Novo nome/).fill('final.txt');
    await page.getByRole('button', { name: 'Renomear' }).click();
    await expect(page.getByText('nota.txt agora se chama final.txt.')).toBeVisible();
    await page.getByRole('button', { name: 'Ações de final.txt' }).click();
    const [baixado] = await Promise.all([page.waitForEvent('download'), page.getByRole('link', { name: 'Baixar' }).click()]);
    expect(readFileSync(await baixado.path(), 'utf8')).toBe('minha');
    await page.getByRole('button', { name: 'Apagar' }).click();
    await page.getByRole('button', { name: 'Apagar' }).click();
    await expect(page.getByText('final.txt foi apagado.')).toBeVisible();
    expect(noServidor('ls', PASTA)).not.toContain('final.txt');
  });
});

test('envia arquivos, pergunta antes de substituir e apaga a pasta', async ({ page }) => {
  await abrirPasta(page);
  await page.getByRole('button', { name: 'Nova pasta' }).click();
  await page.getByLabel(/^Nome/).fill('envios');
  await page.getByRole('button', { name: 'Criar' }).click();
  await page.getByRole('button', { name: /^envios/ }).click();
  await expect(page.getByText('Pasta vazia.')).toBeVisible();

  const enviar = (texto) => page.locator('input[type=file]').setInputFiles({ name: 'dado.txt', mimeType: 'text/plain', buffer: Buffer.from(texto) });
  const envio = janela(page, 'Enviar arquivos');
  await enviar('primeiro');
  await expect(envio.getByText('Enviado', { exact: true })).toBeVisible();
  await envio.getByRole('button', { name: 'Fechar' }).last().click();
  // Fechar uma janela volta uma entrada do histórico: outra, aberta no mesmo instante, fecharia junto.
  await expect.poll(() => page.evaluate(() => history.state?.vlLayer ?? 0)).toBe(0);
  await enviar('segundo');
  await expect(envio.getByText('Já existe nesta pasta.')).toBeVisible();
  expect(ler('envios/dado.txt')).toBe('primeiro');
  await envio.getByRole('button', { name: 'Substituir' }).click();
  await expect(envio.getByText('Enviado', { exact: true })).toBeVisible();
  expect(ler('envios/dado.txt')).toBe('segundo');
  await envio.getByRole('button', { name: 'Fechar' }).last().click();

  await page.getByRole('navigation', { name: 'Caminho' }).getByRole('button').first().click();
  await page.getByRole('button', { name: 'Ações de envios' }).click();
  await page.getByRole('button', { name: 'Apagar' }).click();
  await expect(page.getByRole('button', { name: 'Apagar' })).toBeDisabled();
  await page.getByLabel(/para confirmar/).fill('envios');
  await page.getByRole('button', { name: 'Apagar' }).click();
  await expect(page.getByText('envios foi apagado.')).toBeVisible();
  expect(noServidor('ls', PASTA)).not.toContain('envios');
});
