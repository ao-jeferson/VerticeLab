// Preferências do painel: itens ocultos e grupos. Ficam no navegador (localStorage).
import { get, writable } from 'svelte/store';
import { apiPost } from './api.js';
import { toggleSectionMap } from './collapse.js';

const KEY = 'vl-prefs';
const EMPTY = { hidden: [], groups: {}, widgets: [], compactApps: false, appsView: null, appOrder: [], collapsedGroups: [], collapsedSections: {}, openBehavior: 'auto', mobileAppsView: 'lista', mobileStoreView: 'grade', mobileFavorites: [], pinnedApps: [] };

function load() {
  try {
    return { ...EMPTY, ...JSON.parse(localStorage.getItem(KEY) || '{}') };
  } catch {
    return { ...EMPTY };
  }
}

export const prefs = writable(load());

prefs.subscribe((value) => {
  if (typeof localStorage !== 'undefined') localStorage.setItem(KEY, JSON.stringify(value));
});

export function togglePinnedApp(key) {
  prefs.update((p) => {
    const list = p.pinnedApps ?? [];
    return { ...p, pinnedApps: list.includes(key) ? list.filter((k) => k !== key) : [...list, key] };
  });
}

export function toggleHidden(name) {
  prefs.update((p) => ({
    ...p,
    hidden: p.hidden.includes(name) ? p.hidden.filter((n) => n !== name) : [...p.hidden, name],
  }));
}

// Grupo recolhido só na tela deste navegador; no Organizar, todo grupo aparece aberto.
export function toggleCollapsed(id) {
  prefs.update((p) => {
    const list = p.collapsedGroups ?? [];
    return { ...p, collapsedGroups: list.includes(id) ? list.filter((g) => g !== id) : [...list, id] };
  });
}

// Seção recolhível lembrada neste aparelho; só o desvio do padrão fica guardado.
export function toggleSection(id, defaultOpen = true) {
  prefs.update((p) => ({ ...p, collapsedSections: toggleSectionMap(p.collapsedSections, id, defaultOpen) }));
}

// Ordem dos cards de apps no Início, por key. Fica no navegador, como os grupos.
export function setAppOrder(keys) {
  prefs.update((p) => ({ ...p, appOrder: keys }));
}

export function setGroup(name, group) {
  prefs.update((p) => {
    const groups = { ...p.groups };
    if (group) groups[name] = group;
    else delete groups[name];
    return { ...p, groups };
  });
}

// Os widgets ficavam no navegador; agora são da conta. Leva os antigos uma vez e devolve se levou algum.
// O que a API recusar continua aqui e é tentado de novo na próxima vez.
export async function moveLocalWidgets() {
  let moved = false;
  for (const w of get(prefs).widgets) {
    try { await apiPost('/api/widgets', { kind: w.kind, target: w.target, title: w.title }); } catch { continue; }
    moved = true;
    prefs.update((p) => ({ ...p, widgets: p.widgets.filter((x) => x.id !== w.id) }));
  }
  return moved;
}
