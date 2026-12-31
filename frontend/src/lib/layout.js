// Layout do Início: os grupos (containers com nome) e a ordem dos apps soltos. Ponto de verdade é a API;
// aqui só as contas, sem tocar na tela. Um app está num grupo ou solto, nunca nos dois.
import { sortByOrder } from './apps.js';

export const EMPTY_LAYOUT = { order: [], groups: [], home: { items: [] } };

const without = (list, key) => list.filter((k) => k !== key);

// Insere `key` antes de `before` na lista; sem `before`, no fim.
function insertBefore(list, key, before) {
  const at = before == null ? -1 : list.indexOf(before);
  if (at < 0) return [...list, key];
  return [...list.slice(0, at), key, ...list.slice(at)];
}

// Seções na ordem da tela: primeiro os apps soltos (sem nome), depois cada grupo, na ordem dos grupos.
export function sectionsFor(apps, layout = EMPTY_LAYOUT) {
  const byKey = new Map(apps.map((a) => [a.key, a]));
  const grouped = new Set(layout.groups.flatMap((g) => g.keys));
  const loose = sortByOrder(apps.filter((a) => !grouped.has(a.key)), layout.order);
  return [
    { id: null, name: null, apps: loose },
    ...layout.groups.map((g) => ({ id: g.id, name: g.name, apps: g.keys.map((k) => byKey.get(k)).filter(Boolean) })),
  ];
}

// Coloca o app num grupo (ou solto, com groupId null), antes de `beforeKey` (ou no fim).
export function placeApp(layout, key, groupId = null, beforeKey = null) {
  const groups = layout.groups.map((g) => ({ ...g, keys: without(g.keys, key) }));
  const order = without(layout.order, key);
  if (groupId == null) return { ...layout, order: insertBefore(order, key, beforeKey), groups };
  const target = groups.find((g) => g.id === groupId);
  if (!target) return layout;
  target.keys = insertBefore(target.keys, key, beforeKey);
  return { ...layout, order, groups };
}

// Sobe ou desce o app dentro da seção dele. `sectionKeys` é a ordem que a pessoa vê.
export function nudgeInSection(layout, key, step, sectionKeys, groupId = null) {
  const idx = sectionKeys.indexOf(key);
  if (idx < 0) return layout;
  if (step < 0) return idx === 0 ? layout : placeApp(layout, key, groupId, sectionKeys[idx - 1]);
  if (idx >= sectionKeys.length - 1) return layout;
  return placeApp(layout, key, groupId, sectionKeys[idx + 2] ?? null);
}

// Troca o nome do grupo; o nome vazio ou longo demais não muda nada (a API também confere).
export function renameGroup(layout, id, name) {
  const clean = String(name ?? '').split(/\s+/).filter(Boolean).join(' ').slice(0, 40);
  if (!clean) return layout;
  return { ...layout, groups: layout.groups.map((g) => (g.id === id ? { ...g, name: clean } : g)) };
}

export function addGroup(layout, name, id) {
  return { ...layout, groups: [...layout.groups, { id, name, keys: [] }] };
}

// Apagar um grupo não apaga os apps: eles voltam para a seção solta, no fim.
export function removeGroup(layout, id) {
  const gone = layout.groups.find((g) => g.id === id);
  if (!gone) return layout;
  return { ...layout, order: [...layout.order, ...gone.keys], groups: layout.groups.filter((g) => g.id !== id) };
}

// Move um grupo antes de `beforeId` (ou para o fim).
export function moveGroup(layout, id, beforeId = null) {
  const moving = layout.groups.find((g) => g.id === id);
  if (!moving || id === beforeId) return layout;
  const rest = layout.groups.filter((g) => g.id !== id);
  const at = beforeId == null ? -1 : rest.findIndex((g) => g.id === beforeId);
  const groups = at < 0 ? [...rest, moving] : [...rest.slice(0, at), moving, ...rest.slice(at)];
  return { ...layout, groups };
}

export function nudgeGroup(layout, id, step) {
  const idx = layout.groups.findIndex((g) => g.id === id);
  if (idx < 0) return layout;
  if (step < 0) return idx === 0 ? layout : moveGroup(layout, id, layout.groups[idx - 1].id);
  if (idx >= layout.groups.length - 1) return layout;
  return moveGroup(layout, id, layout.groups[idx + 2]?.id ?? null);
}

export function groupOf(layout, key) {
  return layout.groups.find((g) => g.keys.includes(key))?.id ?? null;
}
