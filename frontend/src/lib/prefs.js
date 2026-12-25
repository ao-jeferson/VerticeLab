// Preferências do painel: itens ocultos, grupos e widgets. Ficam no navegador (localStorage).
import { writable } from 'svelte/store';

const KEY = 'vl-prefs';
const EMPTY = { hidden: [], groups: {}, widgets: [], compactApps: false };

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

export function toggleHidden(name) {
  prefs.update((p) => ({
    ...p,
    hidden: p.hidden.includes(name) ? p.hidden.filter((n) => n !== name) : [...p.hidden, name],
  }));
}

export function setGroup(name, group) {
  prefs.update((p) => {
    const groups = { ...p.groups };
    if (group) groups[name] = group;
    else delete groups[name];
    return { ...p, groups };
  });
}

export function addWidget(widget) {
  prefs.update((p) => ({ ...p, widgets: [...p.widgets, { id: crypto.randomUUID(), ...widget }] }));
}

export function removeWidget(id) {
  prefs.update((p) => ({ ...p, widgets: p.widgets.filter((w) => w.id !== id) }));
}
