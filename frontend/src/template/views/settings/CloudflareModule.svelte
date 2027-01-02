<script>
  import { t } from '../../../lib/i18n.js';
  // Acesso do painel à Cloudflare, usado para criar o endereço de um app. Só aparece em servidor com túnel.
  import { onMount } from 'svelte';
  import { Cloud } from 'lucide-svelte';
  import { api, apiPost } from '../../../lib/api.js';
  import CloudflareToken from '../../../components/CloudflareToken.svelte';
  export let onError = () => {};
  export let onInfo = () => {};

  let status = null, busy = false, replacing = false;
  const load = async () => { status = await api('/api/cloudflare').catch(() => null); };
  onMount(load);

  async function forget() {
    busy = true;
    try { await apiPost('/api/cloudflare/token', { token: '' }); onInfo($t('cf.tokenDeleted')); await load(); }
    catch (e) { onError(e.message); }
    busy = false;
  }
</script>

{#if status?.available}
  <div class="panel vl-glass">
    <h3><Cloud size={16} /> {$t('cf.addresses')}</h3>
    <p class="muted">{$t('cf.addressesHelp')}</p>
    {#if status.token && !replacing}
      <div class="row"><span class="vl-badge vl-badge-green">{$t('secret.configured')}</span>
        <button class="vl-btn vl-btn-sm" type="button" disabled={busy} on:click={() => (replacing = true)}>{$t('secret.replace')}</button>
        <button class="vl-btn vl-btn-sm" type="button" disabled={busy} on:click={forget}>{$t('cf.deleteToken')}</button></div>
    {:else}
      {#if !status.token}<p class="muted">{$t('secret.notConfigured')}</p>{/if}
      <CloudflareToken permissions={status.permissions} onSaved={() => { replacing = false; onInfo($t('cf.tokenSavedMsg')); load(); }} />
      {#if replacing}<div class="row"><button class="vl-btn vl-btn-sm" type="button" on:click={() => (replacing = false)}>{$t('common.cancel')}</button></div>{/if}
    {/if}
  </div>
{/if}

<style>
  .panel { padding: 18px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; gap: 12px; }
  h3 { margin: 0; display: flex; align-items: center; gap: 8px; font-size: 15px; }
  .muted { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  .row { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
</style>
