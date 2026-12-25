// Cache local (por dispositivo) para mostrar a última resposta da API enquanto
// a nova chega. Nunca guarda segredo: só respostas de leitura já exibidas.
export function readCache(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

export function writeCache(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Armazenamento cheio ou bloqueado: o painel segue sem cache.
  }
}
