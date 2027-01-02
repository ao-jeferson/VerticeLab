// Regras de tela dos alertas.
import { apiPost } from './api.js';
import { alerts } from './live.js';
import { tr } from './i18n.js';

export const KIND_LABELS = {
  disk: 'notif.kind.disk',
  memory: 'notif.kind.memory',
  temp: 'notif.kind.temp',
  app: 'notif.kind.app',
  service: 'notif.kind.service',
  smart: 'notif.kind.smart',
  backup: 'notif.kind.backup',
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
  if (min < 1) return tr('hi.lessThanMin');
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

// Banner de alerta ativo: aparece por 10 s e some; o mesmo assunto já visto
// não interrompe de novo. Reaparece só com assunto novo, severidade maior ou
// contagem materialmente maior (pelo menos +3 ocorrências desde o visto).
export const ALERT_BANNER_MS = 10000;

const SEVERITY_RANK = { info: 0, aviso: 1, warning: 1, alerta: 2, error: 3, erro: 3, critical: 4, critico: 4, 'crítico': 4 };

export function alertSeverity(a) {
  const raw = String(a?.severity || a?.level || '').toLowerCase();
  return SEVERITY_RANK[raw] ?? 2;
}

/** Assinatura do que já foi exibido: assunto -> { count, severity }. */
export function alertBannerSignature(grouped) {
  const sig = {};
  for (const a of grouped || []) {
    sig[a.subject || alertSubject(a)] = { count: a.count || 1, severity: alertSeverity(a) };
  }
  return sig;
}

/** Há algo novo o bastante para o banner voltar? */
export function hasNewBannerAlerts(seen, grouped) {
  for (const a of grouped || []) {
    const prev = seen?.[a.subject || alertSubject(a)];
    if (!prev) return true;
    if (alertSeverity(a) > (prev.severity ?? 0)) return true;
    if ((a.count || 1) >= (prev.count || 1) + 3) return true;
  }
  return false;
}

/** Esquece assuntos que sumiram: se voltarem depois, são episódio novo. */
export function pruneBannerSignature(seen, grouped) {
  const current = new Set((grouped || []).map((a) => a.subject || alertSubject(a)));
  return Object.fromEntries(Object.entries(seen || {}).filter(([k]) => current.has(k)));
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
