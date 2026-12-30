// Como abrir um container/app a partir do painel [C6].
// auto: no navegador abre o app em nova aba; na PWA instalada abre o
// detalhe no painel, para o app externo não sequestrar a janela do painel.
export const OPEN_MODES = ['auto', 'panel', 'tab', 'system', 'ask'];

export function normalizeOpenMode(mode) {
  return OPEN_MODES.includes(mode) ? mode : 'auto';
}

export function resolveOpenAction(mode, standalone = false) {
  const m = normalizeOpenMode(mode);
  if (m === 'auto') return standalone ? 'panel' : 'tab';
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
  (openWindow ?? ((u, t, f) => globalThis.open(u, t, f)))(url, '_blank', 'noreferrer');
  return 'tab';
}
