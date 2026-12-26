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
