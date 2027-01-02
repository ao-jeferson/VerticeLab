// Sino, aba Alertas do celular e Operação: alertas calculados no servidor (/api/alerts) e atividades recentes.
// Limites, espera e silêncio valem para todos os lugares porque a regra fica em um só, no servidor.
// Lido/não lido fica neste navegador (localStorage): o servidor guarda só os alertas e o histórico, de todas as contas.
import { derived, get, writable } from 'svelte/store';
import { alerts, activity } from './live.js';
import { deleteAlerts, KIND_LABELS } from './alerts.js';

// Atividades tiradas do sino, só neste navegador: o registro completo continua em Histórico.
const KEY = 'vl-hidden-activity';
const SEEN_KEY = 'vl-seen-notifications';
const SEEN_LIMIT = 300;

function readList(key) {
  try { return JSON.parse(localStorage.getItem(key)) || []; } catch { return []; }
}
function saveList(key, list) {
  try { localStorage.setItem(key, JSON.stringify(list)); } catch { /* vale só até recarregar */ }
}

const hidden = writable(readList(KEY));
const seen = writable(readList(SEEN_KEY));

// Tipo define ícone e cor. "alerta" e "erro" vêm do estado do servidor; os demais, do registro de atividades.
export const TYPE_LABEL_KEYS = {
  alerta: 'notif.type.alert',
  erro: 'notif.type.error',
  auth: 'notif.type.auth',
  setup: 'notif.type.setup',
  aviso: 'notif.type.warning',
  info: 'notif.type.info',
};

const AUTH_ACTIONS = ['autenticação', 'auth', 'usuários'];
const SETUP_ACTIONS = ['setup', 'configuração', 'configuracao'];
const WARN_ACTIONS = ['histórico', 'notificações', 'alertas', 'backup'];

export function alertType(kind) {
  if (kind === 'app' || kind === 'backup') return 'erro';
  return 'alerta';
}

export function activityType(a) {
  const action = (a.action || '').toLowerCase();
  const detail = (a.detail || '').toLowerCase();
  if (/falh|erro|não conseg|nao conseg/.test(detail)) return 'erro';
  if (AUTH_ACTIONS.includes(action)) return 'auth';
  if (SETUP_ACTIONS.includes(action)) return 'setup';
  if (WARN_ACTIONS.includes(action)) return 'aviso';
  return 'info';
}

export const notifications = derived([alerts, activity, hidden], ([$alerts, $activity, $hidden]) => [
  ...($alerts.data?.alerts ?? []).map((a) => ({
    id: `alert:${a.key}:${a.since}`, key: a.key, level: 'alerta', type: alertType(a.kind),
    text: a.text, time: a.since, app: a.app, kind: a.kind, kindLabelKey: KIND_LABELS[a.kind] ?? '',
  })),
  ...($activity.data?.activity ?? []).slice(0, 30).filter((a) => !$hidden.includes(a.id))
    .map((a) => ({
      id: `activity:${a.id}`, activity: a.id, level: 'info', type: activityType(a),
      text: `${a.action}: ${a.detail}`, time: a.time, action: a.action, detail: a.detail,
    })),
]);

/** Ids já marcados como lidos neste navegador. */
export const seenIds = derived(seen, ($seen) => new Set($seen));

/** Itens ainda não vistos. Conta no sino. */
export const unread = derived([notifications, seen], ([$items, $seen]) => $items.filter((n) => !$seen.includes(n.id)));

/** Marca como vistos os ids dados (ao abrir o painel). Guarda só os mais recentes. */
export function markSeen(ids) {
  const next = [...new Set([...get(seen), ...ids])].slice(-SEEN_LIMIT);
  seen.set(next);
  saveList(SEEN_KEY, next);
}

/** Tira da lista. O alerta excluído volta só se o problema acabar e acontecer de novo. */
export async function dismiss(items) {
  const keys = items.filter((i) => i.key).map((i) => i.key);
  const gone = items.filter((i) => i.activity).map((i) => i.activity);
  if (gone.length) {
    const next = [...new Set([...get(hidden), ...gone])].sort((a, b) => b - a).slice(0, 50);
    hidden.set(next);
    saveList(KEY, next);
  }
  if (keys.length) await deleteAlerts({ keys });
}

export { groupNotifications, notificationOrigin, notificationSubject, notificationTarget } from './notification-groups.js';
