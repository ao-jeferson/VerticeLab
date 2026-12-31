<script>
  // Configurações da PWA [C6]: estado neste aparelho, instalar, atualizar,
  // cache, offline e como abrir container/app. Push mora em Notificações.
  import { onMount } from 'svelte';
  import { Bell, Download, RefreshCw, Smartphone, Trash2 } from 'lucide-svelte';
  import SettingsBlock from './SettingsBlock.svelte';
  import { t } from '../../../lib/i18n.js';
  import { isStandalone } from '../../../lib/pwa.js';
  import { prefs } from '../../../lib/prefs.js';
  import { normalizeOpenMode, OPEN_MODES } from '../../../lib/open-behavior.js';
  import { settingsSection } from '../../store.js';

  export let onError = () => {};
  export let onInfo = () => {};

  let standalone = isStandalone();
  let offline = typeof navigator !== 'undefined' && !navigator.onLine;
  let installPrompt = null;
  let checking = false;
  let updateReady = false;

  $: mode = normalizeOpenMode($prefs.openBehavior);

  onMount(() => {
    const beforeInstall = (e) => { e.preventDefault(); installPrompt = e; };
    const installed = () => { installPrompt = null; standalone = true; };
    const online = () => (offline = false);
    const goOffline = () => (offline = true);
    window.addEventListener('beforeinstallprompt', beforeInstall);
    window.addEventListener('appinstalled', installed);
    window.addEventListener('online', online);
    window.addEventListener('offline', goOffline);
    checkWaiting();
    return () => {
      window.removeEventListener('beforeinstallprompt', beforeInstall);
      window.removeEventListener('appinstalled', installed);
      window.removeEventListener('online', online);
      window.removeEventListener('offline', goOffline);
    };
  });

  async function registration() {
    if (!('serviceWorker' in navigator)) return null;
    return (await navigator.serviceWorker.getRegistration('/')) ?? null;
  }

  async function checkWaiting() {
    const reg = await registration().catch(() => null);
    updateReady = !!reg?.waiting;
  }

  async function install() {
    if (!installPrompt) return;
    installPrompt.prompt();
    const choice = await installPrompt.userChoice.catch(() => null);
    installPrompt = null;
    if (choice?.outcome === 'accepted') standalone = true;
  }

  async function checkUpdate() {
    checking = true;
    try {
      const reg = await registration();
      if (!reg) { onInfo($t('pwa.upToDate')); return; }
      await reg.update();
      // Dá um instante para o worker novo chegar a "waiting".
      await new Promise((r) => setTimeout(r, 600));
      updateReady = !!reg.waiting;
      onInfo(updateReady ? $t('pwa.updateReady') : $t('pwa.upToDate'));
    } catch (e) {
      onError(e.message);
    } finally {
      checking = false;
    }
  }

  async function applyUpdate() {
    const reg = await registration().catch(() => null);
    if (reg?.waiting) {
      navigator.serviceWorker.addEventListener('controllerchange', () => location.reload(), { once: true });
      reg.waiting.postMessage({ type: 'SKIP_WAITING' });
    } else {
      location.reload();
    }
  }

  async function clearCache() {
    if (!confirm($t('pwa.clearConfirm'))) return;
    try {
      if ('caches' in window) {
        const keys = await caches.keys();
        await Promise.all(keys.map((k) => caches.delete(k)));
      }
      location.reload();
    } catch (e) {
      onError(e.message);
    }
  }

  function chooseMode(m) {
    prefs.update((p) => ({ ...p, openBehavior: m }));
  }
</script>

<SettingsBlock collapseId="settings-pwa" title={$t('pwa.title')} hint={$t('pwa.hint')} id="pwa-title">
  <Smartphone slot="icon" size={16} />
  <p class="state"><span class="vl-dot {standalone ? 'vl-dot-green' : 'vl-dot-amber'}"></span>
    {standalone ? $t('pwa.installed') : $t('pwa.browser')}</p>
  <p class="muted">{offline ? $t('pwa.offline') : $t('pwa.online')}</p>

  <div class="actions">
    {#if !standalone && installPrompt}
      <button type="button" class="vl-btn vl-btn-primary" on:click={install}><Download size={15} /> {$t('pwa.install')}</button>
    {/if}
    <button type="button" class="vl-btn" on:click={checkUpdate} disabled={checking}>
      <RefreshCw size={15} /> {$t('pwa.checkUpdate')}
    </button>
    {#if updateReady}
      <button type="button" class="vl-btn vl-btn-primary" on:click={applyUpdate}>{$t('pwa.applyUpdate')}</button>
    {/if}
    <button type="button" class="vl-btn" on:click={clearCache}><Trash2 size={15} /> {$t('pwa.clearCache')}</button>
  </div>
  {#if !standalone}<p class="muted">{$t('pwa.installHelp')}</p>{/if}
  <p class="muted">{$t('pwa.clearCacheHelp')}</p>
  <p class="muted"><Bell size={13} /> {$t('pwa.push')}
    <button type="button" class="link" on:click={() => settingsSection.set('notificacoes')}>{$t('settings.section.notificacoes')}</button>
  </p>
</SettingsBlock>

<SettingsBlock collapseId="settings-pwa-open" defaultOpen={false} title={$t('pwa.openTitle')} hint={$t('pwa.openHint')} id="pwa-open-title">
  <Download slot="icon" size={16} />
  <div class="modes" role="radiogroup" aria-label={$t('pwa.openTitle')}>
    {#each OPEN_MODES as m}
      <label class="mode" class:active={mode === m}>
        <input type="radio" name="open-behavior" value={m} checked={mode === m} on:change={() => chooseMode(m)} />
        <span>
          <strong>{$t(`pwa.open.${m}`)}</strong>
          <small>{$t(`pwa.open.${m}Help`)}</small>
        </span>
      </label>
    {/each}
  </div>
</SettingsBlock>

<style>
  .state { display: flex; align-items: center; gap: 8px; margin: 0; font-size: 14px; }
  .muted { margin: 0; font-size: 13px; color: var(--vl-text-muted); overflow-wrap: anywhere; }
  .actions { display: flex; gap: 8px; flex-wrap: wrap; }
  .actions .vl-btn { min-height: 44px; }
  .link { border: 0; background: none; padding: 0; color: var(--vl-accent-text); font: inherit; cursor: pointer; text-decoration: underline; }
  .modes { display: flex; flex-direction: column; gap: 8px; }
  .mode { display: flex; gap: 10px; align-items: flex-start; padding: 12px; border: 1px solid var(--vl-border); border-radius: 12px; cursor: pointer; min-height: 44px; }
  .mode.active { border-color: var(--vl-accent); background: var(--vl-accent-soft); }
  .mode input { margin-top: 3px; width: 18px; height: 18px; flex: none; }
  .mode span { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
  .mode strong { font-size: 14px; }
  .mode small { font-size: 13px; color: var(--vl-text-muted); overflow-wrap: anywhere; }
</style>
