// Acompanha um deploy pedido ao Komodo, que roda em segundo plano no servidor.
import { api } from './api.js';
import { DICT } from './i18n.js';
const pt = (key) => DICT['pt-BR'][key] ?? key;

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
export function deployResult(published, deploy, name, tr) {
  if (deploy.state === 'ok') return { ...published, message: tr ? tr('ap.deploy.installed').replace('{name}', name) : `${name} instalado.` };
  if (deploy.state === 'failed') {
    const message = tr ? tr('ap.deploy.failed').replace('{name}', name).replace('{error}', deploy.error ?? '') : `${name} foi para o Git, mas a instalação falhou. ${deploy.error}`;
    return { ...published, failed: true, message };
  }
  const message = tr ? tr('ap.deploy.unconfirmed').replace('{name}', name) : `${name} foi para o Git, mas ainda não há confirmação da instalação. Veja o andamento no Komodo.`;
  return { ...published, komodo_warnings: [message], message };
}

// Testa o endereço do app no domínio, insistindo por `limit` ms enquanto ele não abre.
export async function waitAddress(name, keepGoing = () => true, { fetcher = api, interval = 4000, limit = 0, tr = pt } = {}) {
  const deadline = Date.now() + limit;
  for (;;) {
    let r;
    try {
      r = await fetcher(`/api/apps/${encodeURIComponent(name)}/address`);
    } catch (e) {
      r = { state: 'unknown', url: '', message: tr('av.deploy.addressFail').replace('{error}', e.message) };
    }
    if (r.state === 'ok' || r.state === 'none' || !keepGoing() || Date.now() + interval > deadline) return r;
    await new Promise((done) => setTimeout(done, interval));
  }
}
