// Regras da instalação pela Loja, sem tela: formulário inicial, corpo enviado à API e leitura da resposta.
const DEFAULT_ENV = [['TZ', 'America/Sao_Paulo'], ['PUID', '1000'], ['PGID', '1000']];

// Mesma lista de app/app_options.py; um teste compara as duas.
export const CAPABILITIES = [
  'AUDIT_CONTROL', 'AUDIT_READ', 'BLOCK_SUSPEND', 'BPF', 'CHECKPOINT_RESTORE', 'DAC_READ_SEARCH', 'IPC_LOCK',
  'IPC_OWNER', 'LEASE', 'LINUX_IMMUTABLE', 'MAC_ADMIN', 'MAC_OVERRIDE', 'NET_ADMIN', 'NET_BROADCAST',
  'PERFMON', 'SYS_ADMIN', 'SYS_BOOT', 'SYS_MODULE', 'SYS_NICE', 'SYS_PACCT', 'SYS_PTRACE',
  'SYS_RAWIO', 'SYS_RESOURCE', 'SYS_TIME', 'SYS_TTY_CONFIG', 'SYSLOG', 'WAKE_ALARM',
];

const defaultOptions = () => ({
  env: DEFAULT_ENV.map(([name, value]) => ({ name, value, secret: false })),
  host_port: null, ports: [], host_folders: [], network: 'proxy', restart: 'unless-stopped',
  memory_mb: null, cpu: 'normal', command: '', devices: [], capabilities: [], privileged: false,
});

export function installDefaults(app) {
  return {
    image: app.image || `${app.id}:latest`,
    port: app.port || 8080,
    subdomain: app.id,
    auth_mode: 'auth', // a API só aceita 'auth' ou 'public'
    rate_limit: false,
    with_postgres: false,
    volumes: (app.volumes ?? ['/data']).join('\n'),
    options: defaultOptions(),
    accept_data_loss: false,
    accept_risks: false,
  };
}

// App já publicado: o formulário abre com o que está no Git (`current` de GET /api/apps/<app>/options).
export function installFromPublished(app, current) {
  const base = installDefaults(app);
  return {
    ...base,
    ...current,
    port: current.port ?? base.port,
    volumes: current.volumes.join('\n'),
    options: { ...base.options, ...current.options },
  };
}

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
export function installPayload(app, form) {
  return {
    app_id: app.id,
    image: form.image.trim(),
    port: Number(form.port),
    subdomain: form.subdomain.trim().toLowerCase() || app.id,
    auth_mode: form.auth_mode,
    rate_limit: form.rate_limit,
    with_postgres: form.with_postgres,
    volumes: form.volumes.split('\n').map((v) => v.trim()).filter(Boolean),
    options: cleanOptions(form.options),
    accept_data_loss: form.accept_data_loss,
    accept_risks: form.accept_risks,
  };
}

// O push pode dar certo e o Komodo não confirmar o deploy: isso é aviso, não sucesso.
export function publishTone(result) {
  if (result.failed) return 'error';
  return result.komodo_warnings?.length ? 'warn' : 'ok';
}

export function catalogQuery({ q = '', category = '', page = 1 }) {
  return '/api/catalog?' + new URLSearchParams({ q, category, page: String(page), per_page: '24' });
}
