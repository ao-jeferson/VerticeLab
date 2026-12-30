<script>
  // Avisos da PWA: instalar, offline e nova versão. Discretos, dispensáveis
  // e acima da barra inferior no celular (safe-area incluída).
  import { onMount } from 'svelte';
  import { Download, RefreshCw, WifiOff, X } from 'lucide-svelte';
  import { registerPwa, isStandalone, shouldShowInstall, installDismissed, dismissInstall } from '../lib/pwa.js';

  let installPrompt = null;
  let dismissed = installDismissed();
  let standalone = isStandalone();
  let offline = typeof navigator !== 'undefined' && !navigator.onLine;
  let applyUpdate = null;

  $: showInstall = shouldShowInstall({ standalone, dismissed, hasPrompt: !!installPrompt });

  onMount(() => {
    const stopPwa = registerPwa({ onUpdate: (apply) => (applyUpdate = apply) });
    const beforeInstall = (e) => {
      e.preventDefault();
      installPrompt = e;
    };
    const installed = () => {
      installPrompt = null;
      standalone = true;
    };
    const online = () => (offline = false);
    const goOffline = () => (offline = true);
    window.addEventListener('beforeinstallprompt', beforeInstall);
    window.addEventListener('appinstalled', installed);
    window.addEventListener('online', online);
    window.addEventListener('offline', goOffline);
    return () => {
      stopPwa();
      window.removeEventListener('beforeinstallprompt', beforeInstall);
      window.removeEventListener('appinstalled', installed);
      window.removeEventListener('online', online);
      window.removeEventListener('offline', goOffline);
    };
  });

  async function install() {
    if (!installPrompt) return;
    installPrompt.prompt();
    const choice = await installPrompt.userChoice.catch(() => null);
    installPrompt = null;
    if (choice?.outcome !== 'accepted') dismiss();
  }

  function dismiss() {
    dismissed = true;
    dismissInstall();
  }
</script>

{#if offline}
  <div class="pwa-banner" role="status">
    <WifiOff size={17} />
    <span>Sem conexão com o painel. Os dados podem estar desatualizados.</span>
  </div>
{:else if applyUpdate}
  <div class="pwa-banner" role="status">
    <RefreshCw size={17} />
    <span>Nova versão do VerticeLab disponível.</span>
    <button type="button" class="pwa-action" on:click={() => applyUpdate?.()}>Atualizar</button>
    <button type="button" class="pwa-close" aria-label="Agora não" on:click={() => (applyUpdate = null)}><X size={16} /></button>
  </div>
{:else if showInstall}
  <div class="pwa-banner" role="status">
    <Download size={17} />
    <span>Instale o VerticeLab como app neste aparelho.</span>
    <button type="button" class="pwa-action" on:click={install}>Instalar app</button>
    <button type="button" class="pwa-close" aria-label="Não instalar" on:click={dismiss}><X size={16} /></button>
  </div>
{/if}

<style>
  .pwa-banner {
    position: fixed;
    left: 50%;
    transform: translateX(-50%);
    bottom: calc(84px + env(safe-area-inset-bottom, 0px));
    z-index: 90;
    display: flex;
    align-items: center;
    gap: 10px;
    width: calc(100% - 24px);
    max-width: 520px;
    min-height: 48px;
    padding: 8px 12px;
    border: 1px solid var(--vl-border-strong, var(--vl-border));
    border-radius: 14px;
    background: var(--vl-raised, var(--vl-surface));
    color: var(--vl-text);
    box-shadow: var(--vl-shadow);
    font-size: 14px;
  }
  .pwa-banner span { flex: 1; min-width: 0; }
  .pwa-action {
    min-height: 40px;
    padding: 0 14px;
    border: 0;
    border-radius: 10px;
    background: var(--vl-accent);
    color: var(--vl-on-accent, #fff);
    font-weight: 700;
    cursor: pointer;
    white-space: nowrap;
  }
  .pwa-close {
    width: 40px;
    height: 40px;
    display: grid;
    place-items: center;
    border: 0;
    background: transparent;
    color: var(--vl-text-muted);
    cursor: pointer;
  }
  @media (min-width: 769px) {
    .pwa-banner { bottom: calc(20px + env(safe-area-inset-bottom, 0px)); }
  }
</style>
