// Estado do túnel da Cloudflare no assistente (ver infra_apply.tunnel_state no servidor).
import { tr } from './i18n.js';
// Um túnel recém-criado pode ser recusado por alguns segundos: só depois deste prazo a falha vale.
export const SETTLE_MS = 20000;

const FAILURES = {
  rejected: 'su.tunnelRejected',
  network: 'su.tunnelNetwork',
  connecting: 'su.tunnelSlow',
  off: 'su.tunnelOff',
};

/** O que mostrar para o estado `state`, `elapsed` ms depois de ligar o túnel. */
export function tunnelView(state, elapsed) {
  if (state === 'connected') return { tone: 'ok', text: tr('su.tunnelConnectedText') };
  if (!state || elapsed < SETTLE_MS) return { tone: 'wait', text: tr('su.tunnelConnecting') };
  return { tone: state === 'rejected' || state === 'off' ? 'error' : 'warn', text: tr(FAILURES[state] || FAILURES.connecting) };
}
