// [C23] Grade customizável do Início (estilo Átrio/CasaOS): apps, widgets
// existentes e pastas (os grupos de sempre) numa grade só. A ordem salva
// fica na conta, em /api/home-layout (campo home.items). Aqui só as contas:
// item salvo que não existe mais some, item novo entra no fim, e app dentro
// de pasta é representado pela pasta, nunca solto ao mesmo tempo.
import { sectionsFor } from './layout.js';

export const HOME_KINDS = ['app', 'widget', 'group'];

export const itemId = (item) => `${item.kind}:${item.key}`;

export function normalizeHomeItems(raw) {
  if (!Array.isArray(raw)) return [];
  const seen = new Set();
  const out = [];
  for (const item of raw) {
    if (!item || !HOME_KINDS.includes(item.kind)) continue;
    const key = String(item.key ?? '');
    if (!key || key.length > 200) continue;
    const id = `${item.kind}:${key}`;
    if (seen.has(id)) continue;
    seen.add(id);
    out.push({ kind: item.kind, key, span: item.span === 2 ? 2 : 1, board: String(item.board || 'casa') });
  }
  return out;
}

// Itens que a grade mostra, na ordem: primeiro os salvos que ainda existem,
// depois os novos (widgets na ordem deles, apps soltos, pastas). Sem nada
// salvo, é widgets, depois apps e pastas — o Início de antes, numa grade só.
export function buildCanvasItems({ apps = [], widgets = [], layout, saved = [], board = 'casa' } = {}) {
  const sections = sectionsFor(apps, layout);
  const loose = sections[0]?.apps ?? [];
  const folders = sections.slice(1);
  const available = new Map();
  for (const w of widgets) available.set(`widget:${w.id}`, { kind: 'widget', key: String(w.id), span: w.span === 2 ? 2 : 1, board });
  for (const a of loose) available.set(`app:${a.key}`, { kind: 'app', key: a.key, span: 1, board });
  for (const g of folders) available.set(`group:${g.id}`, { kind: 'group', key: g.id, span: 1, board });

  const items = [];
  const used = new Set();
  for (const item of normalizeHomeItems(saved)) {
    const found = available.get(itemId(item));
    if (!found || used.has(itemId(item))) continue;
    used.add(itemId(item));
    items.push({ ...found, span: item.span, board: item.board || board });
  }
  for (const [id, item] of available) {
    if (!used.has(id)) items.push(item);
  }
  return items;
}

// Move o item para antes do alvo (ou para o fim, sem alvo). Arrastar e
// teclado usam a mesma conta.
export function moveHomeItem(items, id, beforeId = null) {
  const from = items.findIndex((i) => itemId(i) === id);
  if (from < 0 || id === beforeId) return items;
  const next = [...items];
  const [moving] = next.splice(from, 1);
  const at = beforeId == null ? -1 : next.findIndex((i) => itemId(i) === beforeId);
  if (at < 0) next.push(moving);
  else next.splice(at, 0, moving);
  return next;
}

export function nudgeHomeItem(items, id, step) {
  const idx = items.findIndex((i) => itemId(i) === id);
  if (idx < 0) return items;
  if (step < 0) return idx === 0 ? items : moveHomeItem(items, id, itemId(items[idx - 1]));
  if (idx >= items.length - 1) return items;
  return moveHomeItem(items, id, items[idx + 2] ? itemId(items[idx + 2]) : null);
}

export function removeHomeItem(items, id) {
  return items.filter((i) => itemId(i) !== id);
}

export function addHomeItem(items, item) {
  const clean = normalizeHomeItems([item]);
  if (!clean.length || items.some((i) => itemId(i) === itemId(clean[0]))) return items;
  return [...items, clean[0]];
}

// Largura do item na grade: 1 ou 2 colunas (widget redimensionável [C23]).
export function setHomeItemSpan(items, id, span) {
  return items.map((i) => (itemId(i) === id ? { ...i, span: span === 2 ? 2 : 1 } : i));
}

export function toggleHomeItemSpan(items, id) {
  const item = items.find((i) => itemId(i) === id);
  return item ? setHomeItemSpan(items, id, item.span === 2 ? 1 : 2) : items;
}
