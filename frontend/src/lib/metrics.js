// Leitura e formato das métricas ao longo do tempo, iguais nos gráficos do servidor e dos apps.
import { writable } from 'svelte/store';
import { formatBytes } from './format.js';

const number = (v, locale = 'pt-BR') => v.toLocaleString(locale, { maximumFractionDigits: 1 });
export const percent = (v, locale) => `${number(v, locale)}%`;
export const celsius = (v) => `${number(v)} °C`;
export const rate = (v, locale) => `${formatBytes(v, locale)}/s`;
export const stats = (s, format, labels = ['Mínimo', 'Média', 'Pico']) => [[labels[0], format(s.min)], [labels[1], format(s.avg)], [labels[2], format(s.max)]];

// Busca de novo a cada minuto e ao mudar o pedido. O valor antigo fica até o novo chegar:
// loaded diz a que pedido ele pertence.
export function periodic(fetcher, intervalMs = 60000) {
  const { subscribe, update } = writable({ data: null, loaded: '', error: '', errorDetail: '' });
  let current;
  let timer;
  async function load(wanted) {
    current = wanted;
    clearTimeout(timer);
    try {
      const data = await fetcher(wanted);
      if (current === wanted) update(() => ({ data, loaded: wanted, error: '', errorDetail: '' }));
    } catch (e) {
      if (current === wanted) update((s) => ({ ...s, error: `Não foi possível ler as métricas: ${e.message}`, errorDetail: e.message }));
    }
    if (current === wanted) { clearTimeout(timer); timer = setTimeout(() => load(wanted), intervalMs); }
  }
  return { subscribe, load, stop: () => { current = undefined; clearTimeout(timer); } };
}
