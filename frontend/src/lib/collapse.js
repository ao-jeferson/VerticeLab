// Estado de seções recolhíveis: só guarda o desvio do padrão, por aparelho.
// Sem registro, vale o padrão da tela (ação principal aberta, detalhe longo fechado).
export function sectionOpen(map, id, defaultOpen = true) {
  const saved = map?.[id];
  return typeof saved === 'boolean' ? saved : defaultOpen;
}

export function toggleSectionMap(map, id, defaultOpen = true) {
  const next = { ...(map ?? {}) };
  const open = !sectionOpen(next, id, defaultOpen);
  if (open === defaultOpen) delete next[id];
  else next[id] = open;
  return next;
}

// Busca/filtro ativo reabre a lista recolhida: resultado nunca fica escondido.
export function searchForcesOpen(query) {
  return typeof query === 'string' && query.trim().length > 0;
}

// Contador do cabeçalho: visível mesmo recolhida; com filtro, mostra x de y.
export function countBadge(shown, total = shown) {
  const s = Number(shown) || 0;
  const t = Number(total) || 0;
  return s === t ? String(t) : `${s} de ${t}`;
}
