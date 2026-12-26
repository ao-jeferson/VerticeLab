// Sino, aba Alertas do celular e Operação: alertas calculados no servidor (/api/alerts) e atividades recentes.
// Limites, espera e silêncio valem para todos os lugares porque a regra fica em um só, no servidor.
import { derived } from 'svelte/store';
import { alerts, activity } from './live.js';

export const notifications = derived([alerts, activity], ([$alerts, $activity]) => [
  ...($alerts.data?.alerts ?? []).map((a) => ({ level: 'alerta', text: a.text, time: a.since, app: a.app, kind: a.kind })),
  ...($activity.data?.activity ?? []).slice(0, 10).map((a) => ({ level: 'info', text: `${a.action}: ${a.detail}`, time: a.time })),
]);
