// Apps fixados (pin) na tela Apps/Início: seção Fixados no topo, sem duplicar
// o app na seção dele. Fica neste aparelho (prefs), como escondidos.
export const togglePinned = (keys = [], key) =>
  keys.includes(key) ? keys.filter((k) => k !== key) : [...keys, key];

export const isPinned = (keys = [], key) => keys.includes(key);

// Seções com Fixados primeiro; fora de Organizar o fixado sai da seção de
// origem. Em Organizar, grupos voltam ao normal para arrastar/mover.
export function withPinnedSection(sections = [], pinnedKeys = [], pinnedName = 'Fixados') {
  const pinned = new Set(pinnedKeys);
  if (!pinned.size) return sections;
  const shown = sections.flatMap((s) => s.shown ?? s.apps ?? []).filter((a) => pinned.has(a.key));
  if (!shown.length) return sections;
  const rest = sections.map((s) => ({
    ...s,
    apps: (s.apps ?? []).filter((a) => !pinned.has(a.key)),
    shown: (s.shown ?? s.apps ?? []).filter((a) => !pinned.has(a.key)),
  }));
  return [{ id: '__pinned', name: pinnedName, apps: shown, shown, pinned: true }, ...rest];
}
