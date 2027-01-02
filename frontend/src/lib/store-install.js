// Regras da instalação pela Loja, sem tela: formulário inicial, corpo enviado à API e leitura da resposta.
import { plain } from './search.js';
const DEFAULT_ENV = [['TZ', 'America/Sao_Paulo'], ['PUID', '1000'], ['PGID', '1000']];

// Mesma lista de app/app_options.py; um teste compara as duas.
export const CAPABILITIES = [
  'AUDIT_CONTROL', 'AUDIT_READ', 'BLOCK_SUSPEND', 'BPF', 'CHECKPOINT_RESTORE', 'DAC_READ_SEARCH', 'IPC_LOCK',
  'IPC_OWNER', 'LEASE', 'LINUX_IMMUTABLE', 'MAC_ADMIN', 'MAC_OVERRIDE', 'NET_ADMIN', 'NET_BROADCAST',
  'PERFMON', 'SYS_ADMIN', 'SYS_BOOT', 'SYS_MODULE', 'SYS_NICE', 'SYS_PACCT', 'SYS_PTRACE',
  'SYS_RAWIO', 'SYS_RESOURCE', 'SYS_TIME', 'SYS_TTY_CONFIG', 'SYSLOG', 'WAKE_ALARM',
];

function randomKey() {
  const bytes = crypto.getRandomValues(new Uint8Array(32));
  return `base64:${btoa(String.fromCharCode(...bytes))}`;
}

// Só letras e números: serve em endereço de banco sem precisar de escape.
export function randomPassword() {
  return [...crypto.getRandomValues(new Uint8Array(20))].map((b) => b.toString(16).padStart(2, '0')).join('');
}

// Nome que o servidor usa no Postgres incluído (_build_app_compose em app/main.py).
export const databaseVariable = (appId) => `${appId.toUpperCase().replaceAll('-', '_')}_DB_PASSWORD`;

// Incluir o Postgres já traz a senha dele, criada na hora. Tirar o Postgres tira a senha.
export function withDatabase(appId, env, on) {
  const name = databaseVariable(appId);
  if (!on) return env.filter((e) => e.name.trim() !== name);
  return env.some((e) => e.name.trim() === name) ? env : [...env, { name, value: randomPassword(), secret: true }];
}

export const looksSecret = (name) => /PASS|SECRET|TOKEN|KEY|PWD|CREDENTIAL/i.test(name);

// Valores pedidos na conferência do arquivo: vão para o Komodo, como as senhas, porque é ele que os troca no compose.
export function withValues(env, values) {
  const typed = Object.entries(values).filter(([, value]) => value);
  const names = new Set(typed.map(([name]) => name));
  return [...env.filter((e) => !names.has(e.name.trim())), ...typed.map(([name, value]) => ({ name, value, secret: true }))];
}

// `defaults` do catálogo: o que o app exige para iniciar (comando e variáveis).
const defaultOptions = (defaults = {}) => ({
  env: [
    ...DEFAULT_ENV.map(([name, value]) => ({ name, value, secret: false })),
    ...(defaults.env ?? []).map((e) => ({ name: e.name, value: e.generate ? randomKey() : e.value ?? '', secret: !!e.secret })),
  ],
  host_port: null, ports: [], host_folders: [], network: 'proxy', restart: 'unless-stopped',
  memory_mb: null, cpu: 'normal', command: defaults.command ?? '', devices: [], capabilities: [], privileged: false,
  docker_socket: false, // só marcado pela pessoa, e só aparece para app que pede (defaults.docker_socket)
});

// Apps que aceitam a senha do VerticeLab (espelho de app/app_login.py: LOGIN_VARS e REGISTER_APPS).
export const LOGIN_APPS = ['grafana', 'code-server', 'pgadmin', 'vikunja'];
export const supportsLogin = (appId) => LOGIN_APPS.includes(appId);

// Integração com IA (campo ai do catálogo): estado do formulário, salvo no compose publicado.
export const AI_ENDPOINT = 'http://ai-gateway:8080/v1';
export const aiDefaults = (app) => ({
  enabled: false,
  model: app.ai?.default_model ?? 'geral',
  endpoint: AI_ENDPOINT,
  api_key: '', // só vai no publicar; fica como segredo no Komodo, fora do Git
});

export function installDefaults(app) {
  const withPostgres = !!app.defaults?.with_postgres;
  const options = { ...defaultOptions(app.defaults), login_mode: supportsLogin(app.id) ? 'panel' : 'own' };
  if (withPostgres) options.env = withDatabase(app.id, options.env, true);
  return {
    login_password: '', // só vai com login_mode "panel"; não fica no Git nem na prévia
    image: app.image || '',
    port: app.port || 8080,
    subdomain: '', // vazio: o formulário mostra a rota padrão e a publicação usa o id do app
    auth_mode: 'auth', // a API só aceita 'auth' ou 'public'
    server: '', // vazio é este host; outro servidor do Komodo entra pelo nome
    rate_limit: false,
    backup_daily: true, // 3ª decisão do instalar simples; aplicado depois de publicar, não vai no payload
    with_postgres: withPostgres,
    with_redis: !!app.defaults?.with_redis,
    ai: aiDefaults(app),
    volumes: (app.volumes ?? ['/data']).join('\n'),
    install_volume: '/', // '/' é o volume do sistema, onde fica /srv/stacks
    data_volume: '/', // começa igual ao de instalação; a tela acompanha até a pessoa trocar
    options,
    accept_data_loss: false,
    accept_risks: false,
    accept_image: false,
  };
}

// Instalação antiga pode não ter o que o app exige: entra no formulário, sem mexer no que já existe.
const withDefaults = (app, env) => {
  const names = new Set(env.map((e) => e.name));
  return [...env, ...defaultOptions(app.defaults).env.filter((e) => !names.has(e.name) && app.defaults?.env?.some((d) => d.required && d.name === e.name))];
};

// App já publicado: o formulário abre com o que está no Git (`current` de GET /api/apps/<app>/options).
export function installFromPublished(app, current) {
  const catalogApp = { ...app, ai: app.ai?.kind ? app.ai : current.ai_catalog ?? {}, defaults: app.defaults?.with_postgres ? app.defaults : current.defaults ?? app.defaults };
  const base = installDefaults(catalogApp);
  return {
    ...base,
    ...current,
    port: current.port ?? base.port,
    volumes: current.volumes.join('\n'),
    backup_daily: current.backup_daily ?? true,
    // Estado da IA salvo nas etiquetas do compose; sem etiqueta, desligado.
    ai: { ...base.ai, ...(current.ai ?? {}), api_key: '' },
    options: { ...base.options, ...current.options, env: withDefaults(catalogApp, current.options?.env ?? base.options.env) },
  };
}

// Nome do endereço sem o domínio: quem cola "jellyfin.dominio" não fica com "jellyfin.dominio.dominio".
export function routeName(text, domain = '') {
  let name = (text ?? '').trim().toLowerCase();
  const suffix = domain ? `.${domain.trim().toLowerCase()}` : '';
  if (suffix && name.endsWith(suffix)) name = name.slice(0, -suffix.length);
  return name;
}

// Pasta dos apps em um volume: o do sistema é /srv/stacks, como sempre; os outros ganham verticelab-stacks.
export const storageRoot = (volume = '') => (!volume || volume === '/' ? '/srv/stacks' : `${volume.replace(/\/+$/, '')}/verticelab-stacks`);

const number = (v) => (v === '' || v == null ? null : Number(v));

// Linhas deixadas em branco não vão para a API.
function cleanOptions(o) {
  return {
    ...o,
    env: o.env.filter((e) => e.name.trim() || e.value).map((e) => ({ ...e, name: e.name.trim() })),
    host_port: number(o.host_port),
    memory_mb: number(o.memory_mb),
    ports: o.network === 'host' ? [] : o.ports.filter((p) => p.host || p.container).map((p) => ({ ...p, host: Number(p.host), container: Number(p.container) })),
    host_folders: o.host_folders.filter((f) => f.host.trim() || f.container.trim()),
    devices: o.devices.filter((d) => d.host.trim() || d.container.trim()),
  };
}

// Corpo de POST /api/publish e /api/publish/preview (PublishRequest em app/main.py).
// `yaml`: compose editado à mão, que substitui o gerado pelo formulário.
// `domain`: domínio do servidor, para tirar o sufixo se o nome vier com ele.
export function installPayload(app, form, yaml = null, domain = '') {
  return {
    app_id: app.id,
    image: form.image.trim(),
    port: Number(form.port),
    subdomain: routeName(form.subdomain, domain) || app.id,
    auth_mode: form.auth_mode,
    server: form.server || '',
    rate_limit: form.rate_limit,
    with_postgres: form.with_postgres,
    with_redis: !!form.with_redis,
    ...(app.ai?.kind || form.ai ? { ai: { enabled: !!form.ai?.enabled, model: form.ai?.model ?? 'geral', endpoint: form.ai?.endpoint ?? AI_ENDPOINT, api_key: form.ai?.api_key ?? '' } } : {}),
    volumes: form.volumes.split('\n').map((v) => v.trim()).filter(Boolean),
    install_volume: form.install_volume || '/',
    data_volume: form.data_volume || form.install_volume || '/',
    options: cleanOptions(form.options),
    accept_data_loss: form.accept_data_loss,
    accept_risks: form.accept_risks,
    accept_image: form.accept_image,
    ...(form.options?.login_mode === 'panel' ? { login_password: form.login_password ?? '' } : {}),
    ...(yaml == null ? {} : { custom_compose: yaml }),
  };
}

// Variáveis sem as quais o app não inicia. Em app já publicado a senha em branco mantém a que está no Komodo.
export function missingRequired(app, form, published = false) {
  const filled = new Set(form.options.env.filter((e) => e.value || (published && e.secret)).map((e) => e.name.trim()));
  return (app.defaults?.env ?? []).filter((e) => e.required && !filled.has(e.name)).map((e) => e.name);
}

// Página da imagem no registro, para conferir versões e documentação.
export function imageUrl(image) {
  const path = image.trim().split('@')[0].replace(/:[^/:]*$/, '').replace(/^docker\.io\//, '');
  if (!/^[a-z0-9._/-]+$/.test(path)) return '';
  if (/^lscr\.io\/linuxserver\//.test(path)) return `https://hub.docker.com/r/${path.slice(8)}`;
  if (path.startsWith('ghcr.io/')) return `https://${path}`;
  if (/^[^/]*[.:][^/]*\//.test(path)) return '';
  return `https://hub.docker.com/${path.includes('/') ? 'r' : '_'}/${path}`;
}

// O push pode dar certo e o Komodo não confirmar o deploy: isso é aviso, não sucesso.
export function publishTone(result) {
  if (result.failed) return 'error';
  return result.komodo_warnings?.length ? 'warn' : 'ok';
}

export function catalogQuery({ q = '', category = '', page = 1, sort = '', size = 20 }) {
  // Sem acento e sem caixa: digitar "música" acha o app de música (o servidor
  // compara texto cru, então a normalização acontece aqui, na ida).
  return '/api/catalog?' + new URLSearchParams({ q: plain(q).trim(), category, page: String(page), per_page: String(size), ...(sort && { sort }) });
}

// Validação do instalar simples, antes de gerar o compose: devolve [{field, code}]
// para a tela mostrar a mensagem certa no campo certo (e abrir o avançado se for de lá).
// field: subdomain | hostPort (visíveis) ou image | port (avançado).
export function validateInstallForm(app, form, { domain = '', byIp = false } = {}) {
  const errors = [];
  const portOk = (v) => Number.isInteger(Number(v)) && Number(v) >= 1 && Number(v) <= 65535;
  if (!byIp) {
    const name = routeName(form.subdomain, domain);
    // Vazio vale: usa o id do app. Preenchido tem que ser um rótulo de endereço só.
    if (name && !/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(name)) {
      errors.push({ field: 'subdomain', code: 'subdomainInvalid' });
    }
  } else if (form.options?.host_port !== '' && form.options?.host_port != null && !portOk(form.options.host_port)) {
    errors.push({ field: 'hostPort', code: 'hostPortInvalid' });
  }
  const image = (form.image ?? '').trim();
  if (!image) errors.push({ field: 'image', code: 'imageEmpty' });
  else if (/\s/.test(image)) errors.push({ field: 'image', code: 'imageSpaces' });
  if (!portOk(form.port)) errors.push({ field: 'port', code: 'portInvalid' });
  return errors;
}

// Backup escolhido no instalar simples: o que aplicar depois de publicar, ou null.
// App novo nasce sem agenda (off) e o padrão da tela é ligado: aplica sem a pessoa tocar.
// App que já tinha agenda (daily/weekly) só muda se a pessoa mexeu no campo —
// republicar sem tocar não rebaixa semanal para diário nem desliga o que estava ligado.
export function backupChoiceToApply({ daily, initialFrequency = 'off', touched = false } = {}) {
  const desired = daily ? 'daily' : 'off';
  if (desired === initialFrequency) return null;
  if (!touched && initialFrequency !== 'off') return null;
  return desired;
}
