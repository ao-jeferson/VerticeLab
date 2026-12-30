// Estado da IA para a tela: consulta uma vez e guarda. Para usuário comum, a rota responde 403 e o resultado é null.
import { api } from './api.js';

let cached;
export function aiStatus() {
  cached ??= api('/api/ai/status').catch(() => null);
  return cached;
}
