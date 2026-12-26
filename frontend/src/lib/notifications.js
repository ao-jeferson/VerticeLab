// Sino, aba Alertas do celular e Operação: alertas calculados no servidor (/api/alerts) e atividades recentes.
// Limites, espera e silêncio valem para todos os lugares porque a regra fica em um só, no servidor.
import { derived, get, writable } from 'svelte/store';
import { alerts, activity } from './live.js';
import { deleteAlerts } from './alerts.js';

// Atividades tiradas do sino, só neste navegador: o registro completo continua em Histórico.
const KEY = 'vl-hidden-activity';
function readHidden() {
  try { return JSON.parse(localStorage.getItem(KEY)) || []; } catch { return []; }
}
const hidden = writable(readHidden());

export const notifications = derived([alerts, activity, hidden], ([$alerts, $activity, $hidden]) => [
  ...($alerts.data?.alerts ?? []).map((a) => ({ id: `alert:${a.key}`, key: a.key, level: 'alerta', text: a.text, time: a.since, app: a.app, kind: a.kind })),
  ...($activity.data?.activity ?? []).slice(0, 10).filter((a) => !$hidden.includes(a.id))
    .map((a) => ({ id: `activity:${a.id}`, activity: a.id, level: 'info', text: `${a.action}: ${a.detail}`, time: a.time })),
]);

/** Tira da lista. O alerta excluído volta só se o problema acabar e acontecer de novo. */
export async function dismiss(items) {
  const keys = items.filter((i) => i.key).map((i) => i.key);
  const gone = items.filter((i) => i.activity).map((i) => i.activity);
  if (gone.length) {
    const next = [...new Set([...get(hidden), ...gone])].sort((a, b) => b - a).slice(0, 50);
    hidden.set(next);
    try { localStorage.setItem(KEY, JSON.stringify(next)); } catch { /* vale só até recarregar */ }
  }
  if (keys.length) await deleteAlerts({ keys });
}
