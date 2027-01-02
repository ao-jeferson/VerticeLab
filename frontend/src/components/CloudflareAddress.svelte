<script>
  // Cria o endereço na Cloudflare: mostra o que vai mudar e só grava depois da confirmação.
  import { onMount } from 'svelte';
  import { t } from '../lib/i18n.js';
  import { Cloud } from 'lucide-svelte';
  import { api, apiPost } from '../lib/api.js';
  import CloudflareToken from './CloudflareToken.svelte';
  import Loading from './Loading.svelte';
  export let host;
  export let onCreated = () => {};
  export let auto = false; // logo depois de publicar: cria sozinho o que só acrescenta

  let status = null, open = false, plan = null, accepted = false, busy = '', error = '';
  const load = async () => { status = await api('/api/cloudflare').catch(() => null); };
  onMount(async () => {
    await load();
    if (auto && status?.available && status.token) createAuto();
  });

  // Sem trocar nada, o servidor grava direto. Se o DNS ou a rota apontam para outro lugar, abre a confirmação.
  async function createAuto() {
    busy = 'auto'; error = '';
    try {
      const r = await apiPost('/api/cloudflare/address/auto', { host });
      busy = '';
      if (r.status === 'confirm') read();
      else onCreated();
    } catch (e) { error = e.message; busy = ''; }
  }

  async function read() {
    open = true; plan = null; error = ''; accepted = false;
    if (!status.token) return;
    busy = 'read';
    try { plan = await api(`/api/cloudflare/address?host=${encodeURIComponent(host)}`); } catch (e) { error = e.message; }
    busy = '';
  }
  async function saved() { await load(); read(); }
  async function create() {
    busy = 'write'; error = '';
    try {
      await apiPost('/api/cloudflare/address', { host, code: plan.code });
      open = false;
      onCreated();
    } catch (e) { error = e.message; plan = null; }
    busy = '';
  }
</script>

{#if status?.available}
  {#if busy === 'auto'}
    <Loading inline text={$t('st.cf.creatingAddress')} />
  {:else if !open}
    <button class="vl-btn vl-btn-sm vl-btn-primary" type="button" on:click={read}><Cloud size={14} /> {$t('st.cf.createButton')}</button>
    {#if error}<p class="error" role="alert">{error}</p>{/if}
  {:else}
    <div class="cf" role="group" aria-label={$t('st.cf.createAria')}>
      {#if !status.token}
        <CloudflareToken permissions={status.permissions} onSaved={saved} />
      {:else if busy === 'read'}
        <Loading inline text={$t('st.cf.reading')} />
      {:else if plan && !plan.steps.length}
        <p>{$t('st.cf.alreadyOk')}</p>
      {:else if plan}
        <p><strong>{$t('st.cf.willDo')}</strong></p>
        <ul>{#each plan.steps as step}<li>{step}</li>{/each}</ul>
        {#if plan.replaces.length}
          <p class="risk"><strong>{$t('st.cf.replacesStrong')}</strong> {plan.replaces.join(' ')} {$t('st.cf.replacesAfter')}</p>
          <label><input type="checkbox" bind:checked={accepted} disabled={!!busy} /> {$t('st.cf.understoodSwap')}</label>
        {:else}
          <p class="muted">{$t('st.cf.othersUnchanged')}</p>
        {/if}
      {/if}
      {#if error}<p class="error" role="alert">{error}</p>{/if}
      <div class="actions">
        {#if plan?.steps.length}<button class="vl-btn vl-btn-sm vl-btn-primary" type="button" disabled={!!busy || (plan.replaces.length > 0 && !accepted)} on:click={create}>{#if busy === 'write'}<Loading inline text={$t('st.cf.creating')} />{:else}{$t('st.cf.confirm')}{/if}</button>{/if}
        {#if error && status.token && !plan}<button class="vl-btn vl-btn-sm" type="button" disabled={!!busy} on:click={read}>{$t('st.cf.readAgain')}</button>{/if}
        <button class="vl-btn vl-btn-sm" type="button" disabled={busy === 'write'} on:click={() => (open = false)}>{$t('st.cf.close')}</button>
      </div>
    </div>
  {/if}
{/if}

<style>
  .cf { width: 100%; display: flex; flex-direction: column; gap: 10px; padding-top: 10px; border-top: 1px solid var(--vl-border-strong); font-size: 13px; }
  p { margin: 0; overflow-wrap: anywhere; }
  ul { margin: 0; padding-left: 18px; display: flex; flex-direction: column; gap: 4px; overflow-wrap: anywhere; }
  label { display: flex; align-items: center; gap: 8px; cursor: pointer; }
  .actions { display: flex; flex-wrap: wrap; gap: 8px; }
  .muted { color: var(--vl-text-muted); }
  .risk, .error { color: var(--vl-red); }
</style>
