import { expect, test } from '@playwright/test';
import { APP } from '../servidor/config.js';
import { noServidor } from '../servidor/docker.js';
import { abrirPainelDoApp, esperarApp } from './apoio.js';

const IMAGEM = '127.0.0.1:5000/dullage/flatnotes:latest';
const imagemEmUso = () => noServidor('docker', 'inspect', '-f', '{{.Image}}', APP.id);
const versaoEmUso = () => noServidor('docker', 'inspect', '-f', '{{index .Config.Labels "org.opencontainers.image.version"}}', APP.id);

// Publica uma imagem nova na mesma tag, como faz quem mantém o app.
function publicar(...mudancas) {
  noServidor('docker', 'pull', '-q', IMAGEM);
  const container = noServidor('docker', 'create', IMAGEM);
  noServidor('docker', 'commit', ...mudancas.flatMap((m) => ['--change', m]), container, IMAGEM);
  noServidor('docker', 'rm', container);
  noServidor('docker', 'push', '-q', IMAGEM);
}

async function abrirAtualizacao(page) {
  const painel = await abrirPainelDoApp(page);
  await painel.getByRole('tab', { name: 'Atualização' }).click();
  await painel.getByRole('button', { name: 'Verificar agora' }).click();
  return painel;
}

test('avisa da versão nova, ignora, atualiza e volta sozinho quando ela não funciona', async ({ page, request }) => {
  test.setTimeout(600_000);
  await esperarApp(request);
  const nota = `${APP.url}/api/notes/Antes`;
  expect((await request.post(`${APP.url}/api/notes`, { data: { title: 'Antes', content: 'fica' } })).ok()).toBe(true);
  let painel = await abrirAtualizacao(page);
  await expect(painel.getByText('Em dia', { exact: true })).toBeVisible();

  await test.step('mostra a versão nova e permite ignorar', async () => {
    publicar('LABEL org.opencontainers.image.version=9.9.1');
    await painel.getByRole('button', { name: 'Verificar agora' }).click();
    await expect(painel.getByText('latest: imagem mais recente (9.9.1)')).toBeVisible();
    await painel.getByRole('button', { name: 'Ignorar esta versão' }).click();
    await expect(painel.getByText('Versão ignorada', { exact: true })).toBeVisible();
    await painel.getByRole('button', { name: 'Voltar a avisar' }).click();
    await expect(painel.getByText('Versão nova', { exact: true }).first()).toBeVisible();
  });

  await test.step('atualiza depois de aceitar o aviso, com backup antes, e mantém os dados', async () => {
    const atualizar = painel.getByRole('button', { name: 'Atualizar', exact: true });
    // O Flatnotes grava também dentro do container: sem aceitar a perda, o botão não libera.
    await expect(atualizar).toBeDisabled();
    await painel.getByLabel(/Atualizar mesmo assim/).check();
    await atualizar.click();
    await expect(painel.getByText(/^Atualizado em .*9\.9\.1/)).toBeVisible({ timeout: 240_000 });
    expect(versaoEmUso()).toBe('9.9.1');
    await esperarApp(request);
    expect((await (await request.get(nota)).json()).content).toBe('fica');
    await painel.getByRole('tab', { name: 'Backup' }).click();
    await expect(painel.getByText(/^Antes de atualizar/).first()).toBeVisible();
  });

  await test.step('uma versão que não inicia é desfeita', async () => {
    const antes = imagemEmUso();
    publicar('LABEL org.opencontainers.image.version=9.9.2', 'ENTRYPOINT ["/nao-existe"]');
    painel = await abrirAtualizacao(page);
    await expect(painel.getByText('latest: imagem mais recente (9.9.2)')).toBeVisible();
    await painel.getByLabel(/Atualizar mesmo assim/).check();
    await painel.getByRole('button', { name: 'Atualizar', exact: true }).click();
    await expect(painel.getByText(/^Atualização de .* desfeita/)).toBeVisible({ timeout: 300_000 });
    await expect(painel.getByText('Esta versão já falhou aqui, e o app voltou à anterior.')).toBeVisible();
    expect(imagemEmUso()).toBe(antes);
    await esperarApp(request);
    expect((await (await request.get(nota)).json()).content).toBe('fica');
  });
});
