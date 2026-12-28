// Apps fixados (favoritos) na Loja. Ficam neste navegador; não vão para o servidor.
const KEY = 'vl-loja-favoritas';

export function readFavorites(storage = globalThis.localStorage) {
  try {
    const value = JSON.parse(storage?.getItem(KEY) ?? '[]');
    return Array.isArray(value) ? value.filter((id) => typeof id === 'string') : [];
  } catch {
    return [];
  }
}

export function writeFavorites(ids, storage = globalThis.localStorage) {
  storage?.setItem(KEY, JSON.stringify(ids));
}

export const toggleFavorite = (ids, id) => (ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id]);

// Cópia de um app já instalado: o primeiro sufixo livre a partir de 2 (app2, app3…).
export function nextCopyId(id, taken = []) {
  for (let n = 2; ; n += 1) {
    const candidate = `${id}${n}`;
    if (!taken.includes(candidate)) return candidate;
  }
}
