import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { backupChoiceToApply, CAPABILITIES, catalogQuery, imageUrl, installDefaults, installFromPublished, installPayload, missingRequired, publishTone, routeName, storageRoot, validateInstallForm, withDatabase, withValues } from './store-install.js';

const app = { id: 'uptime-kuma', image: 'louislam/uptime-kuma:1', port: 3001 };

test('formulário começa com os dados do catálogo e acesso protegido', () => {
  const f = installDefaults(app);
  assert.deepEqual([f.image, f.port, f.subdomain, f.auth_mode], ['louislam/uptime-kuma:1', 3001, '', 'auth']);
});

test('corpo da publicação normaliza porta, imagem e subdomínio', () => {
  const body = installPayload(app, { ...installDefaults(app), port: '8081', image: ' x:1 ', subdomain: ' Status ' });
  assert.equal(body.app_id, 'uptime-kuma');
  assert.equal(body.port, 8081);
  assert.equal(body.image, 'x:1');
  assert.equal(body.subdomain, 'status');
  assert.equal(installPayload(app, { ...installDefaults(app), subdomain: ' ' }).subdomain, 'uptime-kuma');
});

test('nome do endereço aceita o domínio junto e usa a rota padrão quando vazio', () => {
  assert.equal(routeName(' Jellyfin.cerbero.top ', 'cerbero.top'), 'jellyfin');
  assert.equal(routeName('wiki', 'cerbero.top'), 'wiki');
  assert.equal(routeName('wiki.outro.net', 'cerbero.top'), 'wiki.outro.net');
  assert.equal(installPayload(app, installDefaults(app), null, 'cerbero.top').subdomain, 'uptime-kuma');
  assert.equal(installPayload(app, { ...installDefaults(app), subdomain: 'uptime.cerbero.top' }, null, 'cerbero.top').subdomain, 'uptime');
});

test('pastas de dados vêm do catálogo e podem ser editadas, uma por linha', () => {
  const f = installDefaults({ ...app, volumes: ['/config', '/downloads'] });
  assert.deepEqual(installPayload(app, f).volumes, ['/config', '/downloads']);
  assert.deepEqual(installPayload(app, { ...f, volumes: ' /config \n\n' }).volumes, ['/config']);
  assert.deepEqual(installPayload(app, installDefaults({ ...app, volumes: [] })).volumes, []);
  assert.deepEqual(installPayload(app, installDefaults(app)).volumes, ['/data']);
  assert.equal(installPayload(app, f).accept_data_loss, false);
});

test('Komodo sem confirmação vira aviso', () => {
  assert.equal(publishTone({ komodo_warnings: ['sem credenciais'] }), 'warn');
  assert.equal(publishTone({ komodo_warnings: [] }), 'ok');
  assert.equal(publishTone({ status: 'unchanged' }), 'ok');
});

test('consulta do catálogo escapa busca e categoria', () => {
  assert.equal(catalogQuery({ q: 'a&b', category: 'Rede/DNS', page: 2 }), '/api/catalog?q=a%26b&category=Rede%2FDNS&page=2&per_page=20');
});

test('painel /legado não usa as rotas /api/stacks renomeadas para /api/apps', () => {
  const html = readFileSync(new URL('../../../app/static/index.html', import.meta.url), 'utf8');
  assert.doesNotMatch(html, /\/api\/stacks\//);
  assert.match(html, /\/api\/apps\/\$\{encodeURIComponent\(app\)\}\/ratelimit/);
  assert.match(html, /\/api\/apps\/\$\{encodeURIComponent\(app\)\}\/geoblock/);
});

test('linhas em branco das opções não vão para a API', () => {
  const f = installDefaults(app);
  f.options = {
    ...f.options, host_port: '', memory_mb: '512',
    env: [...f.options.env, { name: ' ', value: '', secret: false }],
    ports: [{ host: '53', container: '53', protocol: 'udp' }, { host: '', container: '', protocol: 'tcp' }],
    host_folders: [{ host: '', container: '', read_only: true }], devices: [{ host: '', container: '' }],
  };
  const o = installPayload(app, f).options;
  assert.deepEqual(o.env.map((e) => e.name), ['TZ', 'PUID', 'PGID']);
  assert.deepEqual([o.host_port, o.memory_mb, o.host_folders, o.devices], [null, 512, [], []]);
  assert.deepEqual(o.ports, [{ host: 53, container: 53, protocol: 'udp' }]);
  f.options.network = 'host';
  assert.deepEqual(installPayload(app, f).options.ports, []);
});

test('app já publicado abre com as escolhas atuais', () => {
  const current = { image: 'x:2', port: 9000, subdomain: 's', volumes: ['/a', '/b'], options: { restart: 'always', env: [] } };
  const body = installPayload(app, installFromPublished(app, current));
  assert.deepEqual([body.image, body.port, body.volumes, body.options.restart, body.options.env], ['x:2', 9000, ['/a', '/b'], 'always', []]);
  assert.equal(body.options.cpu, 'normal');
  assert.equal(body.accept_risks, false);
});

test('cada instalação começa com opções próprias', () => {
  installDefaults(app).options.ports.push(1);
  assert.deepEqual(installDefaults(app).options.ports, []);
});

test('a lista de permissões é a mesma da API', () => {
  const py = readFileSync(new URL('../../../app/app_options.py', import.meta.url), 'utf8');
  const block = py.match(/CAPABILITIES = \(([\s\S]*?)\)/)[1];
  assert.deepEqual(CAPABILITIES, [...block.matchAll(/"(\w+)"/g)].map((m) => m[1]));
});

test('sem imagem conhecida o campo começa vazio, sem palpite', () => {
  assert.equal(installDefaults({ id: 'app-novo' }).image, '');
});

test('padrões do catálogo entram no comando e nas variáveis', () => {
  const o = installDefaults({ ...app, defaults: { command: 'serve', env: [{ name: 'A', value: '1' }, { name: 'CHAVE', secret: true, generate: true }] } }).options;
  assert.equal(o.command, 'serve');
  assert.deepEqual(o.env[3], { name: 'A', value: '1', secret: false });
  assert.match(o.env[4].value, /^base64:[A-Za-z0-9+/]{43}=$/);
  assert.equal(o.env[4].secret, true);
});

test('variável obrigatória em branco é cobrada, menos a senha já guardada', () => {
  const a = { ...app, defaults: { env: [{ name: 'URL', required: true }, { name: 'SENHA', required: true, secret: true }] } };
  assert.deepEqual(missingRequired(a, installDefaults(a)), ['URL', 'SENHA']);
  assert.deepEqual(missingRequired(a, installDefaults(a), true), ['URL']);
});

test('YAML editado vai junto com as opções', () => {
  assert.equal('custom_compose' in installPayload(app, installDefaults(app)), false);
  const body = installPayload(app, installDefaults(app), 'services: {}');
  assert.equal(body.custom_compose, 'services: {}');
  assert.ok(body.options.env.length);
});

test('ordenação entra na consulta só quando escolhida', () => {
  assert.match(catalogQuery({ sort: 'za' }), /&sort=za$/);
  assert.doesNotMatch(catalogQuery({}), /sort/);
  assert.match(catalogQuery({ size: 0 }), /per_page=0/);
  assert.match(catalogQuery({ q: 'Música Vídeo' }), /q=musica\+video/);
});

test('página da imagem no registro', () => {
  assert.equal(imageUrl('redis:7'), 'https://hub.docker.com/_/redis');
  assert.equal(imageUrl('xhofe/alist:latest'), 'https://hub.docker.com/r/xhofe/alist');
  assert.equal(imageUrl('lscr.io/linuxserver/sonarr:latest'), 'https://hub.docker.com/r/linuxserver/sonarr');
  assert.equal(imageUrl('ghcr.io/requarks/wiki:2'), 'https://ghcr.io/requarks/wiki');
  assert.equal(imageUrl('meu.registro:5000/app:1'), '');
  assert.equal(imageUrl('nome inválido'), '');
});

test('app publicado sem a variável obrigatória ganha a linha, e o resto fica igual', () => {
  const a = { ...app, defaults: { env: [{ name: 'HOSTS', value: '{host}', required: true }, { name: 'EXTRA', value: '1' }] } };
  const current = { image: 'x:1', port: 1, volumes: [], options: { env: [{ name: 'TZ', value: 'UTC', secret: false }] } };
  assert.deepEqual(installFromPublished(a, current).options.env.map((e) => [e.name, e.value]), [['TZ', 'UTC'], ['HOSTS', '{host}']]);
});

test('incluir o Postgres cria a senha uma vez, e tirar o banco tira a senha', () => {
  const on = withDatabase('meu-app', [], true);
  assert.equal(on[0].name, 'MEU_APP_DB_PASSWORD');
  assert.ok(on[0].secret && on[0].value.length >= 32);
  assert.equal(withDatabase('meu-app', on, true), on);
  assert.deepEqual(withDatabase('meu-app', on, false), []);
});

test('valor pedido na conferência troca a linha antiga e vai como senha', () => {
  assert.deepEqual(withValues([{ name: 'A', value: '1', secret: false }, { name: 'B', value: '2', secret: false }], { A: 'x', C: '' }),
    [{ name: 'B', value: '2', secret: false }, { name: 'A', value: 'x', secret: true }]);
});

test('volume de instalação e dos dados: padrão é o do sistema, e os dados seguem a instalação', () => {
  const f = installDefaults(app);
  assert.deepEqual([installPayload(app, f).install_volume, installPayload(app, f).data_volume], ['/', '/']);
  const other = { ...f, install_volume: '/mnt/ssd', data_volume: '/mnt/ssd' };
  assert.deepEqual([installPayload(app, other).install_volume, installPayload(app, other).data_volume], ['/mnt/ssd', '/mnt/ssd']);
  assert.equal(installPayload(app, { ...f, install_volume: '/mnt/ssd', data_volume: '' }).data_volume, '/mnt/ssd');
});

test('pasta dos apps: /srv/stacks no sistema e verticelab-stacks nos outros volumes', () => {
  assert.equal(storageRoot(''), '/srv/stacks');
  assert.equal(storageRoot('/'), '/srv/stacks');
  assert.equal(storageRoot('/mnt/hd/'), '/mnt/hd/verticelab-stacks');
});

test("banco obrigatório do catálogo já vem ligado, com a senha criada", () => {
  const nextcloud = { id: "nextcloud", image: "nextcloud:latest", port: 80, defaults: { with_postgres: true, env: [{ name: "NEXTCLOUD_TRUSTED_DOMAINS", value: "{host}" }] }, ai: { kind: "app", default_model: "geral" } };
  const f = installDefaults(nextcloud);
  assert.equal(f.with_postgres, true);
  assert.equal(f.options.env.find((e) => e.name === "NEXTCLOUD_DB_PASSWORD")?.secret, true);
  assert.equal(installPayload(nextcloud, f).with_postgres, true);
});

test("IA do catálogo entra no corpo da publicação e reabre do estado salvo", () => {
  const webui = { id: "open-webui", image: "ghcr.io/open-webui/open-webui:main", port: 8080, ai: { kind: "env", default_model: "geral" } };
  const f = installDefaults(webui);
  assert.deepEqual([f.ai.enabled, f.ai.model, f.ai.endpoint], [false, "geral", "http://ai-gateway:8080/v1"]);
  f.ai = { enabled: true, model: "codigo", endpoint: "http://ai-gateway:8080/v1", api_key: "chave" };
  assert.deepEqual(installPayload(webui, f).ai, f.ai);
  const current = { image: webui.image, port: 8080, volumes: ["/app/backend/data"], options: { env: [] }, ai: { enabled: true, model: "rapido", endpoint: "http://ai-gateway:8080/v1" }, ai_catalog: webui.ai };
  const reopened = installFromPublished({ id: "open-webui" }, current);
  assert.deepEqual([reopened.ai.enabled, reopened.ai.model, reopened.ai.api_key], [true, "rapido", ""]);
});

test('instalar simples: backup diário ligado por padrão e fora do payload', () => {
  const f = installDefaults(app);
  assert.equal(f.backup_daily, true);
  assert.equal('backup_daily' in installPayload(app, f), false);
});

test('validação clara: endereço, imagem e porta antes de gerar o compose', () => {
  const ok = installDefaults(app);
  assert.deepEqual(validateInstallForm(app, ok, { domain: 'cerbero.top' }), []);
  assert.deepEqual(validateInstallForm(app, { ...ok, subdomain: 'fotos.cerbero.top' }, { domain: 'cerbero.top' }), []);
  const bad = { ...ok, subdomain: 'meu app!', image: ' ', port: 0 };
  assert.deepEqual(validateInstallForm(app, bad, { domain: 'cerbero.top' }).map((e) => e.field), ['subdomain', 'image', 'port']);
  assert.deepEqual(validateInstallForm(app, { ...ok, subdomain: '-comeca-mal' }, {}).map((e) => e.code), ['subdomainInvalid']);
  assert.deepEqual(validateInstallForm(app, { ...ok, image: 'x y:1' }, {}).map((e) => e.code), ['imageSpaces']);
  // Por IP não há subdomínio; a porta do servidor é opcional, mas se vier tem que valer.
  const byIp = { ...ok, subdomain: 'tanto faz!', options: { ...ok.options, host_port: 70000 } };
  assert.deepEqual(validateInstallForm(app, byIp, { byIp: true }).map((e) => e.field), ['hostPort']);
  assert.deepEqual(validateInstallForm(app, { ...byIp, options: { ...ok.options, host_port: '' } }, { byIp: true }), []);
});

test('backup do instalar simples só mexe na agenda quando deve', () => {
  // App novo, padrão ligado, sem tocar: agenda o diário.
  assert.equal(backupChoiceToApply({ daily: true, initialFrequency: 'off' }), 'daily');
  // App novo, desligou: já nasce desligado, nada a fazer.
  assert.equal(backupChoiceToApply({ daily: false, initialFrequency: 'off', touched: true }), null);
  // Republicar sem tocar não rebaixa semanal nem desliga diário.
  assert.equal(backupChoiceToApply({ daily: true, initialFrequency: 'weekly' }), null);
  assert.equal(backupChoiceToApply({ daily: true, initialFrequency: 'daily' }), null);
  // Mexeu no campo: vale a escolha, inclusive desligar.
  assert.equal(backupChoiceToApply({ daily: false, initialFrequency: 'daily', touched: true }), 'off');
  assert.equal(backupChoiceToApply({ daily: true, initialFrequency: 'off', touched: true }), 'daily');
});
