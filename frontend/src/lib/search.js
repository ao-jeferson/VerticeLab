// Busca geral (Ctrl+K). Cada item: { id, group, label, hint, words, run }.
// Sem acento e sem caixa: "música" acha "Musica" e vice-versa. Vale para
// Ctrl+K, Loja, Apps e qualquer filtro digitado.
export const plain = (text) => String(text ?? '').normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();
export const matchesText = (haystack, query) => !plain(query).trim()
  || plain(query).trim().split(/\s+/).every((word) => plain(haystack).includes(word));

// Menor é melhor; null quando alguma palavra da busca não aparece.
function rank(item, query, words) {
  const label = plain(item.label);
  const all = plain(`${item.label} ${item.hint ?? ''} ${item.words ?? ''}`);
  if (!words.every((w) => all.includes(w))) return null;
  if (label === query) return 0;
  if (label.startsWith(query)) return 1;
  if (words.every((w) => ` ${label}`.includes(` ${w}`))) return 2;
  return words.every((w) => label.includes(w)) ? 3 : 4;
}

// Itens que combinam, do melhor para o pior. No empate, vale a ordem em que vieram.
// Sem texto, só os marcados com start: a lista inteira seria longa demais para ajudar.
export function search(items, text, limit = 12) {
  const query = plain(text.trim());
  if (!query) return items.filter((i) => i.start).slice(0, limit);
  const words = query.split(/\s+/);
  return items
    .map((item, i) => ({ item, i, r: rank(item, query, words) }))
    .filter((x) => x.r !== null)
    .sort((a, b) => a.r - b.r || a.i - b.i)
    .slice(0, limit)
    .map((x) => x.item);
}
