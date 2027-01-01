// PWA do VerticeLab: registro do service worker, convite de instalação,
// estado offline e aviso de nova versão. As funções puras são testadas em
// pwa.test.js; o resto só roda no navegador.

export const INSTALL_DISMISSED_KEY = 'verticelab:pwa-instalar-dispensado';

// Atalhos do manifest chegam como /?tela=apps ou /?tela=operacao.
// Apps é a rota 'apps' no celular e no computador ([C13]).
export function initialRoute(search = '', smallScreen = false) {
  const tela = new URLSearchParams(search).get('tela');
  if (tela === 'apps') return 'apps';
  if (tela === 'operacao') return 'operacao';
  if (tela === 'loja') return 'loja';
  if (tela === 'home') return 'inicio-apps';
  return 'inicio';
}

export function isStandalone(win = globalThis) {
  if (win.matchMedia?.('(display-mode: standalone)').matches) return true;
  return win.navigator?.standalone === true; // iOS
}

export function shouldShowInstall({ standalone = false, dismissed = false, hasPrompt = false } = {}) {
  return hasPrompt && !standalone && !dismissed;
}

export function installDismissed(storage = globalThis.localStorage) {
  try {
    return storage?.getItem(INSTALL_DISMISSED_KEY) === '1';
  } catch {
    return false;
  }
}

export function dismissInstall(storage = globalThis.localStorage) {
  try {
    storage?.setItem(INSTALL_DISMISSED_KEY, '1');
  } catch {
    // Sem storage (modo privado), dispensa só nesta sessão.
  }
}

// Registra o SW sempre (não só com push): é o que torna o painel instalável
// e abre o shell offline. Nova versão não troca sozinha: avisa e espera o
// toque em Atualizar, para não recarregar no meio de um formulário.
export function registerPwa({ onUpdate } = {}) {
  if (!import.meta.env?.PROD || !('serviceWorker' in navigator)) return () => {};
  let waiting = null;
  let reloading = false;
  const onControllerChange = () => {
    if (reloading) return;
    reloading = true;
    location.reload();
  };
  navigator.serviceWorker.addEventListener('controllerchange', onControllerChange);
  navigator.serviceWorker
    .register('/sw.js', { scope: '/', updateViaCache: 'none' })
    .then((registration) => {
      const announce = (worker) => {
        if (!worker || !navigator.serviceWorker.controller) return;
        waiting = worker;
        onUpdate?.(() => waiting?.postMessage({ type: 'SKIP_WAITING' }));
      };
      announce(registration.waiting);
      registration.addEventListener('updatefound', () => {
        const worker = registration.installing;
        worker?.addEventListener('statechange', () => {
          if (worker.state === 'installed') announce(worker);
        });
      });
    })
    .catch(() => {
      // Sem SW o painel continua funcionando como site comum.
    });
  return () => navigator.serviceWorker.removeEventListener('controllerchange', onControllerChange);
}
