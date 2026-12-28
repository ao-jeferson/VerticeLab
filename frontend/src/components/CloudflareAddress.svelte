<script>
  // Cria o endereço na Cloudflare: mostra o que vai mudar e só grava depois da confirmação.
  import { onMount } from 'svelte';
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
    <Loading inline text="Criando o endereço na Cloudflare…" />
  {:else if !open}
    <button class="vl-btn vl-btn-sm vl-btn-primary" type="button" on:click={read}><Cloud size={14} /> Criar na Cloudflare…</button>
    {#if error}<p class="error" role="alert">{error}</p>{/if}
  {:else}
    <div class="cf" role="group" aria-label="Criar o endereço na Cloudflare">
      {#if !status.token}
        <CloudflareToken permissions={status.permissions} onSaved={saved} />
      {:else if busy === 'read'}
        <Loading inline text="Lendo a Cloudflare…" />
      {:else if plan && !plan.steps.length}
        <p>O endereço já está certo no túnel e no DNS. A mudança pode levar alguns minutos para valer.</p>
      {:else if plan}
        <p><strong>O painel vai fazer isto na sua conta da Cloudflare:</strong></p>
        <ul>{#each plan.steps as step}<li>{step}</li>{/each}</ul>
        {#if plan.replaces.length}
          <p class="risk"><strong>Isto substitui o destino atual.</strong> {plan.replaces.join(' ')} Quem usa esse endereço hoje passa a abrir este servidor.</p>
          <label><input type="checkbox" bind:checked={accepted} disabled={!!busy} /> Entendi, pode trocar</label>
        {:else}
          <p class="muted">Os outros endereços do domínio não mudam.</p>
        {/if}
      {/if}
      {#if error}<p class="error" role="alert">{error}</p>{/if}
      <div class="actions">
        {#if plan?.steps.length}<button class="vl-btn vl-btn-sm vl-btn-primary" type="button" disabled={!!busy || (plan.replaces.length > 0 && !accepted)} on:click={create}>{#if busy === 'write'}<Loading inline text="Criando…" />{:else}Confirmar{/if}</button>{/if}
        {#if error && status.token && !plan}<button class="vl-btn vl-btn-sm" type="button" disabled={!!busy} on:click={read}>Ler de novo</button>{/if}
        <button class="vl-btn vl-btn-sm" type="button" disabled={busy === 'write'} on:click={() => (open = false)}>Fechar</button>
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
