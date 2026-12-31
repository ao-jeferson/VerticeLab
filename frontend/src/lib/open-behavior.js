// Como abrir um container/app a partir do painel [C6][C21].
// auto: abre o app em nova aba também na PWA instalada [C21]. Quem salvou
// uma preferência explícita diferente de automático continua mandando:
// painel, aba, janela, sistema ou perguntar valem nos dois contextos.
export const OPEN_MODES = ['auto', 'panel', 'tab', 'window', 'system', 'ask'];

export function normalizeOpenMode(mode) {
  return OPEN_MODES.includes(mode) ? mode : 'auto';
}

export function resolveOpenAction(mode, standalone = false) {
  const m = normalizeOpenMode(mode);
  // [C21] Automático é nova aba no navegador e na PWA; `standalone` fica
  // na assinatura para quem chama não mudar.
  if (m === 'auto') return 'tab';
  return m;
}

// Executa a abertura. Dependências injetáveis para teste; no navegador,
// openWindow/navigate/confirmFn caem nos globais.
export function performOpen({ url, name = '', mode = 'auto', standalone = false, explicit = false, panel, openWindow, navigate, confirmFn } = {}) {
  let action = resolveOpenAction(mode, standalone);
  // Botão Abrir explícito (já no detalhe): 'painel' viraria não fazer nada.
  if (explicit && action === 'panel') action = 'tab';
  if (!url) action = 'panel';
  if (action === 'ask') {
    const ask = confirmFn ?? ((msg) => globalThis.confirm?.(msg));
    action = ask(`Abrir ${name || 'o app'} fora do painel?\n\nOK: abre o app em nova aba.\nCancelar: fica no painel, no detalhe do app.`) ? 'tab' : 'panel';
  }
  if (action === 'panel') {
    panel?.();
    return 'panel';
  }
  if (action === 'system') {
    // Sai do painel para o endereço do app; na PWA o sistema entrega
    // o endereço externo ao navegador do aparelho.
    (navigate ?? ((u) => { globalThis.location.href = u; }))(url);
    return 'system';
  }
  const open = openWindow ?? ((u, t, f) => globalThis.open(u, t, f));
  if (action === 'window') {
    // Janela/pop-up onde o navegador permite; se ele bloquear (celular/PWA),
    // cai para a nova aba em vez de não abrir nada.
    const popup = open(url, '_blank', 'noreferrer,popup,width=1100,height=800');
    if (popup) return 'window';
    open(url, '_blank', 'noreferrer');
    return 'tab';
  }
  open(url, '_blank', 'noreferrer');
  return 'tab';
}
