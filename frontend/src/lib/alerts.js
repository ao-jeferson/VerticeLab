// Regras de tela dos alertas.
import { apiPost } from './api.js';
import { alerts } from './live.js';

export const KIND_LABELS = {
  disk: 'Disco cheio',
  memory: 'Memória alta',
  temp: 'Processador quente',
  app: 'App parado ou com falha',
  service: 'Endereço fora do ar',
  smart: 'Saúde do disco (SMART)',
  backup: 'Backup com falha',
};

export async function muteApp(app, muted, hours = 0) {
  const settings = await apiPost('/api/alerts/mute', { app, muted, hours }, 'PUT');
  alerts.refresh();
  return settings;
}

/** Exclui para todos: { keys } dos alertas de agora, { ids } do histórico ou { all: true }. */
export async function deleteAlerts(which) {
  await apiPost('/api/alerts/delete', which);
  await alerts.refresh();
}

// "durou 12 min": o tempo entre o início e o fim de um alerta.
export function duration(from, to) {
  const min = Math.max(0, Math.round((Date.parse(to) - Date.parse(from)) / 60000));
  if (min < 1) return 'menos de 1 min';
  if (min < 60) return `${min} min`;
  const h = Math.floor(min / 60);
  if (h < 24) return min % 60 ? `${h} h ${min % 60} min` : `${h} h`;
  const d = Math.floor(h / 24);
  return h % 24 ? `${d} d ${h % 24} h` : `${d} d`;
}

// Agrupa repetições do mesmo assunto: "Processador a 98 °C" e "a 93 °C" viram um item
// com contagem, texto e horário da ocorrência mais recente. Um assunto, um lugar.
export function alertSubject(a) {
  const text = (a.text || '').toLowerCase().replace(/\d+(?:[.,]\d+)?/g, '#').replace(/\s+/g, ' ').trim();
  return `${a.kind || ''}:${a.app || ''}:${text}`;
}

export function groupAlerts(list) {
  const groups = new Map();
  for (const a of list || []) {
    const key = alertSubject(a);
    const at = a.started || a.since || a.time || '';
    const g = groups.get(key);
    if (!g) {
      groups.set(key, { ...a, subject: key, count: 1, latest: at, open: !a.ended });
    } else {
      g.count += 1;
      g.open = g.open || !a.ended;
      g.notified = g.notified || a.notified;
      if (at >= g.latest) { g.latest = at; g.text = a.text; g.started = a.started ?? g.started; g.since = a.since ?? g.since; }
    }
  }
  return [...groups.values()].sort((x, y) => (y.latest || '').localeCompare(x.latest || ''));
}
