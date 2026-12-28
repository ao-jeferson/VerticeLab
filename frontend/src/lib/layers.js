// Botão Voltar do navegador fecha a janela aberta por cima da tela, em vez de trocar a tela atrás dela.
// Cada janela ocupa uma entrada no histórico, numerada pela profundidade (vlLayer).
// Use em onMount: o retorno de closeOnBack tem release, para chamar ao desmontar.
export function closeOnBack(close, win = window) {
  const { history } = win;
  const depth = (history.state?.vlLayer ?? 0) + 1;
  history.pushState({ ...history.state, vlLayer: depth }, '');
  const onPop = (e) => { if ((e.state?.vlLayer ?? 0) < depth) close(); };
  win.addEventListener('popstate', onPop);
  let left = false;
  return {
    release() {
      win.removeEventListener('popstate', onPop);
      // Fechada pelo X ou por Esc: troca a entrada que ela criou por uma sem janela. Voltar do navegador
      // seria assíncrono e, se outra tela trocasse de rota antes, voltaria para a tela de antes.
      if (!left && history.state?.vlLayer === depth) history.replaceState({ ...history.state, vlLayer: depth - 1 }, '');
    },
    // A janela fecha para ir a outra tela. Voltar é assíncrono e desfaria essa ida: só desmarca a entrada.
    leave() {
      left = true; // A próxima janela pode ter a mesma profundidade desta.
      if (history.state?.vlLayer) history.replaceState({ ...history.state, vlLayer: 0 }, '');
    },
  };
}
