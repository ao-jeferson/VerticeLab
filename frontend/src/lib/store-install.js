// Regras da instalação pela Loja, sem tela: formulário inicial, corpo enviado à API e leitura da resposta.
export const DEFAULT_ENV = 'TZ=America/Sao_Paulo\nPUID=1000\nPGID=1000';

export function installDefaults(app) {
  return {
    image: app.image || `${app.id}:latest`,
    port: app.port || 8080,
    subdomain: app.id,
    auth_mode: 'auth', // a API só aceita 'auth' ou 'public'
    rate_limit: false,
    with_postgres: false,
    env_vars: DEFAULT_ENV,
    volumes: (app.volumes ?? ['/data']).join('\n'),
    accept_data_loss: false,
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
    env_vars: form.env_vars,
    volumes: form.volumes.split('\n').map((v) => v.trim()).filter(Boolean),
    accept_data_loss: form.accept_data_loss,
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
