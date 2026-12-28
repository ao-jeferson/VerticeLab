// Layout do Início guardado na conta (API). Antes ficava só no navegador: a ordem dos apps
// passa para a conta na primeira vez, e depois cada mudança é salva com um pequeno atraso.
import { writable, get } from 'svelte/store';
import { api, apiPost } from './api.js';
import { prefs, setAppOrder } from './prefs.js';
import { EMPTY_LAYOUT } from './layout.js';

export const homeLayout = writable(EMPTY_LAYOUT);
export const layoutError = writable('');

// Só salva depois de ler a conta: sem isso, uma leitura que falhou apagaria o layout do servidor.
let loaded = false;
let timer = null;

export async function loadLayout() {
  if (loaded) return;
  try {
    const data = await api('/api/home-layout');
    loaded = true;
    const legacy = get(prefs).appOrder ?? [];
    if (!data.order.length && !data.groups.length && legacy.length) {
      homeLayout.set({ order: legacy, groups: [] });
      setAppOrder([]);
      await save();
    } else {
      homeLayout.set({ order: data.order, groups: data.groups });
    }
    layoutError.set('');
  } catch (e) {
    layoutError.set(`Não foi possível ler o layout do Início: ${e.message}`);
  }
}

export function changeLayout(next) {
  homeLayout.set(next);
  if (!loaded) return;
  clearTimeout(timer);
  timer = setTimeout(save, 400);
}

async function save() {
  try {
    await apiPost('/api/home-layout', get(homeLayout), 'PUT');
    layoutError.set('');
  } catch (e) {
    layoutError.set(`Não foi possível salvar a ordem: ${e.message}`);
  }
}
