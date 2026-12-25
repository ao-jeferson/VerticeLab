// Acompanha um deploy pedido ao Komodo, que roda em segundo plano no servidor.
import { api } from './api.js';

const LIMIT_MS = 10 * 60 * 1000;

// Espera o fim do deploy. Devolve { state: 'ok' | 'failed' | 'unknown' | 'running', error }.
// keepGoing permite desistir quando a pessoa sai da tela.
export async function waitDeploy(id, keepGoing = () => true, { fetcher = api, interval = 2000, limit = LIMIT_MS } = {}) {
  const deadline = Date.now() + limit;
  let errors = 0;
  while (keepGoing() && Date.now() < deadline) {
    try {
      const r = await fetcher(`/api/deploys/${id}`);
      errors = 0;
      if (r.state !== 'running') return r;
    } catch (e) {
      // Uma consulta perdida não quer dizer que a instalação falhou.
      if (++errors >= 5) return { state: 'unknown', error: e.message };
    }
    await new Promise((done) => setTimeout(done, interval));
  }
  return { state: 'running', error: '' };
}

// Resultado mostrado na tela depois da espera, a partir da resposta da publicação.
export function deployResult(published, deploy, name) {
  if (deploy.state === 'ok') return { ...published, message: `${name} instalado${published.url ? `. Endereço: ${published.url}` : ''}.` };
  if (deploy.state === 'failed') {
    return { ...published, failed: true, message: `${name} foi para o Git, mas a instalação falhou. ${deploy.error}` };
  }
  const message = `${name} foi para o Git, mas ainda não há confirmação da instalação. Veja o andamento no Komodo.`;
  return { ...published, komodo_warnings: [message], message };
}
