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
