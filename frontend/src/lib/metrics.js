// Leitura e formato das métricas ao longo do tempo, iguais nos gráficos do servidor e dos apps.
import { writable } from 'svelte/store';
import { formatBytes } from './format.js';

const number = (v) => v.toLocaleString('pt-BR', { maximumFractionDigits: 1 });
export const percent = (v) => `${number(v)}%`;
export const celsius = (v) => `${number(v)} °C`;
export const rate = (v) => `${formatBytes(v)}/s`;
export const stats = (s, format) => [['Mínimo', format(s.min)], ['Média', format(s.avg)], ['Pico', format(s.max)]];

// Busca de novo a cada minuto e ao mudar o pedido. O valor antigo fica até o novo chegar:
// loaded diz a que pedido ele pertence.
export function periodic(fetcher, intervalMs = 60000) {
  const { subscribe, update } = writable({ data: null, loaded: '', error: '' });
  let current;
  let timer;
  async function load(wanted) {
    current = wanted;
    clearTimeout(timer);
    try {
      const data = await fetcher(wanted);
      if (current === wanted) update(() => ({ data, loaded: wanted, error: '' }));
    } catch (e) {
      if (current === wanted) update((s) => ({ ...s, error: `Não foi possível ler as métricas: ${e.message}` }));
    }
    if (current === wanted) { clearTimeout(timer); timer = setTimeout(() => load(wanted), intervalMs); }
  }
  return { subscribe, load, stop: () => { current = undefined; clearTimeout(timer); } };
}
