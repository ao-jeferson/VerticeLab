// PWA do VerticeLab: registro do service worker, convite de instalação,
// estado offline e aviso de nova versão. As funções puras são testadas em
// pwa.test.js; o resto só roda no navegador.

export const INSTALL_DISMISSED_KEY = 'verticelab:pwa-instalar-dispensado';
export const UPDATE_DISMISSED_KEY = 'verticelab:pwa-atualizacao-dispensada';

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

// Banner de nova versão: dispensar lembra a versão (re-auditoria v4.23,
// regra 2). A mesma versão não volta em reload nenhum; só uma mais nova avisa.
export function compareVersions(a, b) {
  const parts = (v) => String(v ?? '').replace(/^v/i, '').split(/[^0-9]+/).filter(Boolean).map(Number);
  const [pa, pb] = [parts(a), parts(b)];
  if (!pa.length || !pb.length) return String(a ?? '') === String(b ?? '') ? 0 : 1;
  for (let i = 0; i < Math.max(pa.length, pb.length); i += 1) {
    if ((pa[i] ?? 0) !== (pb[i] ?? 0)) return (pa[i] ?? 0) > (pb[i] ?? 0) ? 1 : -1;
  }
  return 0;
}

export function dismissedUpdateVersion(storage = globalThis.localStorage) {
  try { return storage?.getItem(UPDATE_DISMISSED_KEY) || ''; } catch { return ''; }
}

export function dismissUpdate(version, storage = globalThis.localStorage) {
  if (!version) return;
  try { storage?.setItem(UPDATE_DISMISSED_KEY, String(version)); } catch { /* vale só nesta sessão */ }
}

export function shouldShowUpdate(version, dismissed = dismissedUpdateVersion()) {
  if (!version) return true; // sem identidade da versão, avisar é melhor que esconder para sempre
  if (!dismissed || version === dismissed) return !dismissed;
  // Versão semântica: só mais nova que a dispensada avisa. Hash de build
  // (o VERSION do service worker) não tem ordem: diferente é build nova.
  const semver = (v) => /^v?\d+\.\d+/.test(String(v));
  return !(semver(version) && semver(dismissed)) || compareVersions(version, dismissed) > 0;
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
        const apply = () => waiting?.postMessage({ type: 'SKIP_WAITING' });
        // A versão mora no SW novo: pergunta antes de avisar, para o banner
        // dispensado daquela versão nem aparecer. Sem resposta, avisa sem versão.
        let answered = false;
        try {
          const channel = new MessageChannel();
          channel.port1.onmessage = (event) => {
            if (answered) return;
            answered = true;
            onUpdate?.(apply, event.data?.version || '');
          };
          worker.postMessage({ type: 'GET_VERSION' }, [channel.port2]);
          setTimeout(() => { if (!answered) { answered = true; onUpdate?.(apply, ''); } }, 800);
        } catch {
          onUpdate?.(apply, '');
        }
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
