import { expect, test } from '@playwright/test';
import { APP, PORTA_APP } from '../servidor/config.js';
import { noServidor } from '../servidor/docker.js';
import { abrirInicio, esperarApp, irPara } from './apoio.js';

test('instala um app pela Loja', async ({ page, request }) => {
  test.setTimeout(180_000);
  await abrirInicio(page);
  await irPara(page, 'Loja');

  await test.step('encontra o app no catálogo', async () => {
    await page.getByRole('searchbox').fill(APP.id);
    // Pelo cartão do catálogo: o app também pode ser sorteado nas sugestões, com o mesmo nome.
    await page.locator(`[data-app="${APP.id}"]`).click();
    await expect(page.getByRole('heading', { name: 'Flatnotes', level: 1 })).toBeVisible();
  });

  await test.step('revisa o docker-compose antes de publicar', async () => {
    await page.getByLabel('Porta no servidor').first().fill(String(PORTA_APP));
    await page.getByRole('button', { name: 'Revisar instalação' }).click();
    const arquivo = page.getByLabel('Conteúdo do docker-compose.yml');
    await expect(arquivo).toHaveValue(/image: dullage\/flatnotes:latest/);
    await expect(arquivo).toHaveValue(new RegExp(`"${PORTA_APP}:8080"`));
    await expect(arquivo).toHaveValue(/\/srv\/stacks\/flatnotes\S*:\/data/);
    expect(noServidor('docker', 'ps', '-aq', '-f', `name=^${APP.id}$`), 'revisar não instala nada').toBe('');
  });

  await test.step('publica e espera a instalação', async () => {
    await page.getByRole('button', { name: 'Publicar Flatnotes' }).click();
    await expect(page.getByText('Flatnotes instalado.')).toBeVisible({ timeout: 120_000 });
    await expect(page.getByRole('link', { name: APP.url })).toBeVisible();
  });

  await test.step('o arquivo está no Git e o app responde', async () => {
    const noGit = noServidor('docker', 'exec', 'e2e-externos', 'git', '-C', '/git/apps.git', 'show', `main:App/${APP.id}/docker-compose.yml`);
    expect(noGit).toContain('dullage/flatnotes:latest');
    await esperarApp(request);
  });
});
