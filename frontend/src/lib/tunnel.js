// Estado do túnel da Cloudflare no assistente (ver infra_apply.tunnel_state no servidor).
// Um túnel recém-criado pode ser recusado por alguns segundos: só depois deste prazo a falha vale.
export const SETTLE_MS = 20000;

const FAILURES = {
  rejected: 'A Cloudflare recusou o token. Confira se ele é deste túnel e se o túnel ainda existe lá, depois use “Alterar” e cole o token de novo.',
  network: 'O servidor não alcançou a Cloudflare. Confira a internet dele e se a rede libera a saída pela porta 7844, em UDP e TCP. Ele continua tentando.',
  connecting: 'A conexão está demorando mais que o normal. O servidor continua tentando.',
  off: 'O conector do túnel não está rodando neste servidor. Use “Tentar de novo”.',
};

/** O que mostrar para o estado `state`, `elapsed` ms depois de ligar o túnel. */
export function tunnelView(state, elapsed) {
  if (state === 'connected') return { tone: 'ok', text: 'Conectado. A Cloudflare já reconhece este servidor.' };
  if (!state || elapsed < SETTLE_MS) return { tone: 'wait', text: 'Conectando à Cloudflare…' };
  return { tone: state === 'rejected' || state === 'off' ? 'error' : 'warn', text: FAILURES[state] || FAILURES.connecting };
}
