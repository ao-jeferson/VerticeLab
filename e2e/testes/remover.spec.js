import { expect, test } from '@playwright/test';
import { APP } from '../servidor/config.js';
import { noServidor } from '../servidor/docker.js';
import { abrirInicio, abrirPainelDoApp } from './apoio.js';

test('remove o app e os dados, só depois de digitar o nome', async ({ page }) => {
  test.setTimeout(120_000);
  const dados = () => noServidor('sh', '-c', `ls -d /srv/stacks/${APP.id} 2>/dev/null || true`);
  expect(dados()).not.toBe('');
  const painel = await abrirPainelDoApp(page);
  // Com uma versão nova à espera, o painel abre na aba Atualização.
  await painel.getByRole('tab', { name: 'Geral' }).click();
  await painel.getByRole('button', { name: 'Remover…' }).click();
  await painel.getByLabel(/Apagar também os dados/).check();
  const remover = painel.getByRole('button', { name: 'Remover app e dados' });
  await expect(remover).toBeDisabled();
  await painel.getByLabel(/para confirmar/).fill('outro');
  await expect(remover).toBeDisabled();
  await painel.getByLabel(/para confirmar/).fill(APP.id);
  await remover.click();
  await expect(painel.getByText('Este app não está mais na lista do Docker.')).toBeVisible({ timeout: 60_000 });

  expect(noServidor('docker', 'ps', '-aq', '-f', `name=^${APP.id}$`)).toBe('');
  expect(dados()).toBe('');
  expect(noServidor('docker', 'exec', 'e2e-externos', 'git', '-C', '/git/apps.git', 'ls-tree', '-r', '--name-only', 'main')).not.toContain(`App/${APP.id}/`);
  await abrirInicio(page);
  await expect(page.getByRole('button', { name: /^Todos/ }).or(page.getByText('Nenhum app'))).toBeVisible();
  await expect(page.getByRole('link', { name: APP.nome })).toBeHidden();
});
