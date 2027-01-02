// Layout do Início guardado na conta (API). Antes ficava só no navegador: a ordem dos apps
// passa para a conta na primeira vez, e depois cada mudança é salva com um pequeno atraso.
import { writable, get } from 'svelte/store';
import { api, apiPost } from './api.js';
import { prefs, setAppOrder } from './prefs.js';
import { EMPTY_LAYOUT } from './layout.js';
import { t } from './i18n.js';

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
    // Campo ausente na resposta vale como lista vazia, em vez de derrubar a tela do Início.
    const order = data.order ?? [];
    const groups = data.groups ?? [];
    // [C23] Grade customizável do Início; ausente em conta antiga = vazia.
    const home = { items: data.home?.items ?? [], boards: data.home?.boards, activeBoard: data.home?.activeBoard };
    const legacy = get(prefs).appOrder ?? [];
    if (!order.length && !groups.length && legacy.length) {
      homeLayout.set({ order: legacy, groups: [], home });
      setAppOrder([]);
      await save();
    } else {
      homeLayout.set({ order, groups, home });
    }
    layoutError.set('');
  } catch (e) {
    layoutError.set(get(t)('hm.layout.readError').replace('{error}', e.message));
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
    layoutError.set(get(t)('hm.layout.saveError').replace('{error}', e.message));
  }
}

// [C23] Salva só a grade do Início, mantendo ordem e grupos como estão.
export function changeHomeItems(items, boards, activeBoard) {
  const cur = get(homeLayout);
  changeLayout({ ...cur, home: { items, boards: boards ?? cur.home?.boards, activeBoard: activeBoard ?? cur.home?.activeBoard } });
}
export function changeHomeBoards(boards, activeBoard) {
  const cur = get(homeLayout);
  changeLayout({ ...cur, home: { items: cur.home?.items ?? [], boards, activeBoard } });
}
