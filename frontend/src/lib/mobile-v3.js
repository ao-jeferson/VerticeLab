// Lógica pura do mobile v3 (mockups aprovados em 31/12/2026):
// agrupamento denso de Apps, maior consumo e preferência lista/grade.
import { isHidden } from './apps.js';

// Padrão do celular é a lista densa agrupada; grade é alternativa salva.
export function resolveMobileView(prefs = {}, key = 'mobileAppsView') {
  return prefs[key] === 'grade' ? 'grade' : 'lista';
}

export function withMobileView(prefs = {}, key, view) {
  return { ...prefs, [key]: view === 'grade' ? 'grade' : 'lista' };
}

// Grupos da tela Apps: Rodando / Paradas / Acessórios / Escondidos.
// Acessório e escondido nunca somem: têm grupo próprio com contador.
export function groupMobileApps(apps = [], hidden = []) {
  const groups = { running: [], stopped: [], accessories: [], hidden: [] };
  for (const app of apps) {
    if (isHidden(app, hidden)) groups.hidden.push(app);
    else if (app.accessory) groups.accessories.push(app);
    else if (app.state === 'stopped') groups.stopped.push(app);
    else groups.running.push(app);
  }
  return groups;
}

// Maior consumo agora: linhas de /api/metrics/apps ordenadas por CPU média,
// casadas com o app instalado (ícone real e painel). Sem leitura, lista vazia.
export function topConsumers(metricApps = [], installed = [], limit = 5) {
  return [...metricApps]
    .filter((row) => row?.cpu?.avg != null)
    .sort((a, b) => (b.cpu.avg ?? 0) - (a.cpu.avg ?? 0))
    .slice(0, limit)
    .map((row) => ({
      row,
      app: installed.find((a) => a.id === row.app && a.containers?.length) ?? null,
    }));
}

// Uso por app (CPU/memória) para a linha densa; ausente vira null, nunca número inventado.
export function usageByApp(metricApps = []) {
  const map = new Map();
  for (const row of metricApps) {
    if (row?.app) map.set(row.app, { cpu: row.cpu?.avg ?? null, memory: row.memory?.avg ?? null });
  }
  return map;
}

// Favoritos da Visão: escolha salva neste aparelho; sem escolha, os apps
// rodando com endereço entram como ponto de partida editável.
export function favoriteApps(apps = [], savedKeys = [], limit = 10) {
  const saved = savedKeys
    .map((key) => apps.find((a) => a.key === key))
    .filter(Boolean);
  if (saved.length) return saved.slice(0, limit);
  return apps
    .filter((a) => a.state === 'running' && (a.url || a.links?.length) && !a.accessory)
    .slice(0, limit);
}

export function toggleFavoriteKey(keys = [], key) {
  return keys.includes(key) ? keys.filter((k) => k !== key) : [...keys, key];
}
