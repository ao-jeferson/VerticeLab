<script>
  // Menu da conta do redesenho: enxuto e sem item morto — Configurações e
  // segredos, Copiar link (com confirmação) e Sair visível, funcionando.
  import { Link2, LogOut, Settings } from 'lucide-svelte';
  import { activeRoute, settingsSection } from '../store.js';
  import { me } from '../../lib/live.js';
  import { logout } from '../../lib/logout.js';
  import { t } from '../../lib/i18n.js';

  export let open = false;
  export let onClose = () => {};
  let copied = false;

  $: initials = ($me.data?.username ?? '?').slice(0, 2).toUpperCase();

  function goSettings() {
    settingsSection.set('geral');
    activeRoute.set('configuracoes');
    onClose();
  }

  async function copyLink() {
    try {
      await navigator.clipboard.writeText(location.href);
      copied = true;
      setTimeout(() => { copied = false; onClose(); }, 900);
    } catch {
      onClose();
    }
  }
</script>

{#if open}
  <div class="account-menu" role="menu">
    <div class="account-head">
      <span class="account-avatar" aria-hidden="true">{initials}</span>
      <span class="account-copy">
        <strong>{$me.data?.username ?? '—'}</strong>
        <small>{$me.data?.role === 'admin' ? $t('role.admin') : $t('role.user')}</small>
      </span>
    </div>
    <button type="button" role="menuitem" on:click={goSettings}>
      <Settings size={16} /><span>{$t('rd.account.settingsSecrets')}</span>
      <small class="route">/sistema/configuracoes</small>
    </button>
    <button type="button" role="menuitem" on:click={copyLink}>
      <Link2 size={16} /><span>{copied ? $t('common.copied') : $t('rd.account.copyLink')}</span>
    </button>
    <button type="button" role="menuitem" class="sign-out" on:click={logout}>
      <LogOut size={16} /><span>{$t('rd.account.signOut')}</span>
    </button>
  </div>
{/if}

<style>
  .account-menu {
    position: absolute; z-index: 60; width: 280px; max-width: calc(100vw - 24px);
    padding: 6px; border: 1px solid var(--vl-border-strong); border-radius: 10px;
    background: var(--vl-surface-solid); box-shadow: var(--vl-shadow-overlay);
    color: var(--vl-text);
  }
  .account-head {
    display: flex; align-items: center; gap: 10px;
    padding: 9px 10px 11px; border-bottom: 1px solid var(--vl-border); margin-bottom: 5px;
  }
  .account-avatar {
    flex: none; width: 34px; height: 34px; display: grid; place-items: center;
    border-radius: 50%; background: #1b2430; color: var(--vl-text);
    font-size: 12px; font-weight: 750;
  }
  .account-copy { min-width: 0; display: grid; }
  .account-copy strong { font-size: 14px; overflow-wrap: anywhere; }
  .account-copy small { color: var(--vl-text-muted); font-size: 11px; }
  .account-menu button {
    width: 100%; min-height: 42px; display: flex; align-items: center; gap: 10px;
    padding: 8px 10px; border: 0; border-radius: 7px; background: transparent;
    color: var(--vl-text-muted); font: inherit; font-size: 13px; text-align: left; cursor: pointer;
  }
  .account-menu button span { flex: 1; min-width: 0; }
  .account-menu button .route { color: var(--vl-text-dim); font-size: 11px; }
  .account-menu button:hover { background: var(--vl-surface-hover); color: var(--vl-text); }
  .account-menu button.sign-out { color: var(--vl-red); border: 1px solid rgba(239, 68, 68, .35); margin-top: 4px; }
  .account-menu button.sign-out:hover { background: rgba(239, 68, 68, .1); color: var(--vl-red); }
</style>
