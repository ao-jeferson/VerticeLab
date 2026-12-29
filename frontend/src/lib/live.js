// Dados reais do painel: cada store consulta a API enquanto algum componente estiver ouvindo.
import { derived, readable } from 'svelte/store';
import { api } from './api.js';
import { buildApps, markUpdates } from './apps.js';

function live(fetcher, intervalMs) {
  let latest = 0;
  let refresh = async () => {};
  const store = readable({ data: null, error: null, loading: true }, (set) => {
    let stopped = false;
    // Uma leitura antiga pode chegar depois de uma mais nova: só a última pedida vale.
    async function run() {
      const turn = ++latest;
      try {
        const data = await fetcher();
        if (!stopped && turn === latest) set({ data, error: null, loading: false });
      } catch (e) {
        if (!stopped && turn === latest) set({ data: null, error: e.message || 'Erro ao consultar a API.', loading: false });
      }
    }
    refresh = run;
    run();
    const timer = setInterval(run, intervalMs);
    return () => { stopped = true; clearInterval(timer); };
  });
  // refresh: consulta agora, sem esperar o próximo intervalo.
  return { ...store, refresh: () => refresh() };
}

export const system = live(() => api('/api/system'), 5000);
export const smart = live(() => api('/api/disks/smart'), 15000);
export const sensors = live(() => api('/api/system/sensors'), 5000);
export const containers = live(() => api('/api/containers'), 15000);
export const routes = live(() => api('/api/routes'), 30000);
// Apps instalados e atalhos externos: containers agrupados por app, com o endereço e o estado de cada um (ver lib/apps.js).
export const shortcuts = live(() => api('/api/shortcuts'), 60000);
export const appUpdates = live(() => api('/api/app-updates'), 60000);
export const installedApps = derived([containers, routes, shortcuts, appUpdates], ([$c, $r, $s, $u]) => ({
  data: $c.data || $r.data ? markUpdates(buildApps($c.data?.containers, $r.data?.routes, globalThis.location?.hostname, $s.data?.shortcuts), $u.data?.apps) : null,
  error: $c.data?.error ?? $c.error,
  loading: $c.loading,
}));
// Widgets do Início, da conta de quem entrou.
export const widgets = live(() => api('/api/widgets'), 60000);
export const me = live(() => api('/api/auth/me'), 60000);
// A API recusa o que não for permitido (app/access.py); isto só esconde o que daria erro.
export const isAdmin = derived(me, ($m) => $m.data?.role === 'admin');
export const health = live(() => api('/api/health'), 60000);
export const appBackups = live(() => api('/api/app-backups'), 60000);
export const backups = live(() => api('/api/backups'), 60000);
export const network = live(() => api('/api/network'), 5000);
export const apps = live(() => api('/api/apps'), 30000);

// Detalhe GitOps de um app: cria a store sob demanda, uma por nome.
const detailCache = new Map();
export function appGitops(name) {
  if (!detailCache.has(name)) {
    detailCache.set(name, live(() => api(`/api/apps/${encodeURIComponent(name)}/gitops`), 15000));
  }
  return detailCache.get(name);
}
export const history = live(() => api('/api/history'), 60000);
export const catalog = live(() => api('/api/catalog?per_page=12'), 300000);
export const alerts = live(() => api('/api/alerts'), 15000);
export const activity = live(() => api('/api/activity'), 15000);
