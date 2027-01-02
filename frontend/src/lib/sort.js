// Ordenação de tabelas e listas. Função pura: devolve uma cópia, nunca muda a lista original.
// `kinds` diz como comparar cada coluna: 'text' (nome, com acento e número natural), 'number' ou 'date'.

import { currentLocale } from './i18n.js';

export const SORT_KINDS = { text: 'text', number: 'number', date: 'date' };

function compare(a, b, kind) {
  if (kind === 'number' || kind === 'date') {
    // Ausente vai sempre para o fim, nos dois sentidos, para não tomar o topo da lista.
    if (a == null && b == null) return 0;
    if (a == null) return 1;
    if (b == null) return -1;
    return Number(a) - Number(b);
  }
  return String(a ?? '').localeCompare(String(b ?? ''), currentLocale(), { numeric: true, sensitivity: 'base' });
}

/** `sort`: { key, dir: 'asc' | 'desc' } ou null. `kinds`: { coluna: 'text' | 'number' | 'date' }. */
export function sortRows(rows, sort, kinds = {}) {
  if (!Array.isArray(rows)) return [];
  if (!sort || !sort.key) return rows.slice();
  const kind = kinds[sort.key] ?? 'text';
  const sign = sort.dir === 'desc' ? -1 : 1;
  return rows
    .map((row, index) => ({ row, index }))
    .sort((x, y) => {
      const c = compare(x.row[sort.key], y.row[sort.key], kind);
      // Empate: mantém a ordem original, para a lista não embaralhar entre cliques.
      return c === 0 ? x.index - y.index : (kind === 'number' || kind === 'date') && (x.row[sort.key] == null || y.row[sort.key] == null) ? c : sign * c;
    })
    .map(({ row }) => row);
}

/** Próximo estado ao clicar numa coluna: mesma coluna inverte; outra coluna começa pelo `first` dela. */
export function nextSort(current, key, first = 'asc') {
  if (current?.key === key) return { key, dir: current.dir === 'asc' ? 'desc' : 'asc' };
  return { key, dir: first };
}
