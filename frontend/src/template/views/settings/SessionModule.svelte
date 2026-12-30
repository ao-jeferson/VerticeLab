<script>
  import { t } from '../../../lib/i18n.js';
  import { LogOut, UserCircle } from 'lucide-svelte';
  import PasswordForm from './PasswordForm.svelte';
  import TotpForm from './TotpForm.svelte';
  export let me = null;
  export let onError = () => {};

  async function logout() {
    try {
      await fetch('/api/auth/logout', { method: 'POST', credentials: 'same-origin' });
      location.reload();
    } catch (e) { onError(e.message); }
  }
</script>

<div class="panel vl-glass">
  <div class="panel-head"><h3><UserCircle size={16} /> {$t('session.title')}</h3></div>
  {#if me}
    <p class="muted">{$t('session.connectedAs')} <strong>{me.username}</strong> · {me.role === 'admin' ? $t('role.admin') : $t('role.user')}</p>
  {:else}
    <p class="muted">{$t('session.none')}</p>
  {/if}
  {#if me}<PasswordForm {me} />{/if}
  {#if me}<TotpForm />{/if}
  <button class="vl-btn" on:click={logout}><LogOut size={14} /> {$t('session.end')}</button>
</div>

<style>
  .panel { padding: 18px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; gap: 12px; }
  .panel > .vl-btn { align-self: flex-start; }
  .panel-head h3 { margin: 0; display: flex; align-items: center; gap: 8px; font-size: 15px; }
  .muted { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
</style>
