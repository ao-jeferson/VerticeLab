import { expect, test } from '@playwright/test';
import { APP } from '../servidor/config.js';
import { noServidor } from '../servidor/docker.js';
import { abrirInicio, esperarApp, irPara } from './apoio.js';

const nome = () => noServidor('docker', 'inspect', '-f', '{{.Config.Hostname}}', APP.id);
const git = (...args) => noServidor('docker', 'exec', 'e2e-externos', 'git', '-C', '/git/apps.git', ...args);

// Uma mudança feita fora do painel, como quem edita o arquivo no GitHub.
function editarNoGit(hostname) {
  noServidor('docker', 'exec', 'e2e-externos', 'sh', '-ec', `
    rm -rf /tmp/edicao && git clone -q /git/apps.git /tmp/edicao && cd /tmp/edicao
    sed -i 's/^\\( *\\)image:.*/&\\n\\1hostname: ${hostname}/' App/${APP.id}/docker-compose.yml
    git -c user.name=Teste -c user.email=teste@e2e.test commit -qam 'troca o hostname' && git push -q`);
}

test('aplica uma mudança do Git, compara, volta e avança de versão', async ({ page, request }) => {
  test.setTimeout(180_000);
  await esperarApp(request);
  editarNoGit('segunda-versao');
  await abrirInicio(page);
  await irPara(page, 'Apps & GitOps');
  await page.getByLabel('App', { exact: true }).selectOption(APP.id);
  await expect(page.getByRole('heading', { name: APP.id, level: 1 })).toBeVisible();
  const versoes = page.getByRole('region', { name: 'Versões' });
  const confirmacao = versoes.getByRole('group', { name: 'Confirmar troca de versão' });
  const trocar = async (botao) => {
    await versoes.getByRole('button', { name: botao, exact: true }).click();
    await confirmacao.getByRole('button', { name: 'Confirmar' }).click();
    await expect(confirmacao).toBeHidden({ timeout: 60_000 });
  };

  await test.step('Reaplicar traz o que está no Git', async () => {
    await expect(versoes.getByRole('listitem')).toHaveCount(1);
    await trocar('Reaplicar');
    await expect(versoes.getByRole('status')).toHaveText(`${APP.id} reaplicado.`);
    await expect(versoes.getByRole('listitem')).toHaveCount(2);
    await expect(versoes.locator('[aria-current=true]')).toContainText('troca o hostname');
    expect(nome()).toBe('segunda-versao');
  });

  await test.step('compara com a versão anterior', async () => {
    await versoes.getByRole('button', { name: /^Comparar a versão/ }).click();
    await expect(versoes.getByLabel('Mudanças no docker-compose.yml')).toContainText('hostname: segunda-versao');
  });

  await test.step('Voltar mostra a mudança, pode ser cancelado e cria um commit', async () => {
    const commits = Number(git('rev-list', '--count', 'main'));
    await versoes.getByRole('button', { name: 'Voltar', exact: true }).click();
    await expect(confirmacao.getByLabel('Mudanças no docker-compose.yml')).toContainText('hostname: segunda-versao');
    await confirmacao.getByRole('button', { name: 'Cancelar' }).click();
    expect(Number(git('rev-list', '--count', 'main'))).toBe(commits);
    await trocar('Voltar');
    await expect(versoes.getByRole('status')).toContainText('já instalada');
    await expect(versoes.locator('[aria-current=true]')).not.toContainText('troca o hostname');
    expect(nome()).not.toBe('segunda-versao');
    expect(Number(git('rev-list', '--count', 'main'))).toBe(commits + 1);
  });

  await test.step('Avançar volta para a mais nova', async () => {
    await trocar('Avançar');
    await expect(versoes.locator('[aria-current=true]')).toContainText('troca o hostname');
    await expect(versoes.getByRole('button', { name: 'Avançar' })).toBeDisabled();
    expect(nome()).toBe('segunda-versao');
    await esperarApp(request);
  });
});
