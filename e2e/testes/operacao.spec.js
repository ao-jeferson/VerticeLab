import { expect, test } from '@playwright/test';
import { ADMIN, APP } from '../servidor/config.js';
import { noServidor } from '../servidor/docker.js';
import { abrirAjustes, abrirInicio, irPara } from './apoio.js';

// O servidor descartável não tem systemd nem apt: servidor/host.sh responde no lugar deles e anota os pedidos.
const pedidos = () => noServidor('cat', '/var/lib/e2e-host/comandos');

test('a visão geral mostra o servidor, os containers e as implantações', async ({ page }) => {
  await abrirInicio(page);
  await irPara(page, 'Operação');
  await expect(page.getByText(/ containers$/).first()).toBeVisible();
  await expect(page.getByText(/núcleos$/)).toBeVisible();
  await page.getByRole('button', { name: /ver sensores/ }).click();
  await page.getByRole('dialog', { name: 'Sensores de temperatura' }).getByRole('button', { name: 'Fechar' }).click();
  await page.getByRole('button', { name: /Ver discos e SMART/ }).click();
  await page.getByRole('dialog', { name: 'Armazenamento' }).getByRole('button', { name: 'Fechar' }).click();
  await page.getByTitle(`Detalhes e controles de ${APP.id}`).click();
  await expect(page.getByRole('dialog', { name: `App ${APP.nome}` })).toBeVisible();
});

test('troca o nome e o fuso do servidor, e recusa os inválidos', async ({ page }) => {
  await abrirAjustes(page, 'Administração');
  const salvar = (campo) => page.locator('form').filter({ has: page.getByLabel(campo) }).getByRole('button', { name: 'Salvar' });
  await page.getByLabel('Nome do servidor').fill('Nome Inválido');
  await salvar('Nome do servidor').click();
  await expect(page.getByRole('alert')).toContainText('letras minúsculas');
  await page.getByLabel('Nome do servidor').fill('casa');
  await salvar('Nome do servidor').click();
  await expect(async () => expect(pedidos()).toContain('hostnamectl set-hostname casa')).toPass();
  await expect(salvar('Nome do servidor')).toBeDisabled();

  await page.getByLabel('Fuso horário').fill('America/Nao_Existe');
  await salvar('Fuso horário').click();
  await expect(page.getByRole('alert')).toContainText('Este fuso não existe no servidor');
  await page.getByLabel('Fuso horário').fill('America/Recife');
  await salvar('Fuso horário').click();
  await expect(async () => expect(pedidos()).toContain('timedatectl set-timezone America/Recife')).toPass();
  await expect(page.getByText('fuso horário: America/Recife · aceito')).toBeVisible();
});

test('atualiza o sistema e reinicia o servidor só com a senha', async ({ page }) => {
  await abrirAjustes(page, 'Administração');
  const confirmar = async (janela, botao, senha) => {
    const dialogo = page.getByRole('dialog', { name: janela });
    await dialogo.getByLabel('Sua senha').fill(senha);
    await dialogo.getByRole('button', { name: botao }).click();
    return dialogo;
  };
  await expect(page.getByText('2 pacotes podem ser atualizados.')).toBeVisible();
  await page.getByRole('button', { name: 'Instalar atualizações' }).click();
  await expect((await confirmar('Instalar atualizações', 'Instalar agora', 'senha-errada')).getByRole('alert')).toBeVisible();
  expect(pedidos()).not.toContain('systemd-run --unit=verticelab-update');
  await expect(await confirmar('Instalar atualizações', 'Instalar agora', ADMIN.senha)).toBeHidden();
  await expect(page.getByText('A última operação terminou sem erros.')).toBeVisible();
  expect(pedidos()).toContain('systemd-run --unit=verticelab-update');

  await page.getByRole('button', { name: 'Reiniciar servidor' }).click();
  await expect((await confirmar('Reiniciar o servidor', 'Reiniciar agora', 'senha-errada')).getByRole('alert')).toBeVisible();
  expect(pedidos()).not.toContain('systemctl reboot');
  await expect(await confirmar('Reiniciar o servidor', 'Reiniciar agora', ADMIN.senha)).toBeHidden();
  expect(pedidos()).toMatch(/systemd-run --on-active=5 .*systemctl reboot/);
});

test('lê e reinicia os serviços do sistema, menos os essenciais', async ({ page }) => {
  await abrirAjustes(page, 'Administração');
  await page.getByRole('button', { name: 'Abrir', exact: true }).click();
  const servico = (nome) => page.getByRole('listitem').filter({ has: page.getByText(nome, { exact: true }) });
  await expect(servico('docker').getByRole('button', { name: 'Reiniciar' })).toBeDisabled();
  await servico('cron').getByRole('button', { name: 'Logs' }).click();
  await expect(page.getByText(/tarefa de teste executada/)).toBeVisible();
  await servico('cron').getByRole('button', { name: 'Reiniciar' }).click();
  const dialogo = page.getByRole('dialog', { name: 'Reiniciar cron' });
  await dialogo.getByLabel('Sua senha').fill(ADMIN.senha);
  await dialogo.getByRole('button', { name: 'Reiniciar serviço' }).click();
  await expect(dialogo).toBeHidden();
  expect(pedidos()).toContain('systemctl restart -- cron.service');
});

test('soma o disco de cada app e limpa o Docker com a senha', async ({ page }) => {
  test.setTimeout(120_000);
  await abrirAjustes(page, 'Administração');
  await page.getByRole('button', { name: /^Somar/ }).click();
  await expect(page.getByText(/^Soma de /)).toBeVisible({ timeout: 60_000 });
  await expect(page.locator('summary').filter({ hasText: APP.id })).toBeVisible();

  await page.getByRole('button', { name: 'Limpar', exact: true }).click();
  const dialogo = page.getByRole('dialog', { name: 'Limpar o Docker' });
  await dialogo.getByLabel('Sua senha').fill('senha-errada');
  await dialogo.getByRole('button', { name: 'Limpar agora' }).click();
  await expect(dialogo.getByRole('alert')).toBeVisible();
  await dialogo.getByLabel('Sua senha').fill(ADMIN.senha);
  await dialogo.getByRole('button', { name: 'Limpar agora' }).click();
  await expect(dialogo).toBeHidden({ timeout: 60_000 });
  expect(noServidor('docker', 'ps', '-q', '-f', `name=^${APP.id}$`), 'a limpeza não toca nos containers').not.toBe('');
});
