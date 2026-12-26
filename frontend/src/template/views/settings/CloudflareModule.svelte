<script>
  // Acesso do painel à Cloudflare, usado para criar o endereço de um app. Só aparece em servidor com túnel.
  import { onMount } from 'svelte';
  import { Cloud } from 'lucide-svelte';
  import { api, apiPost } from '../../../lib/api.js';
  import CloudflareToken from '../../../components/CloudflareToken.svelte';
  export let onError = () => {};
  export let onInfo = () => {};

  let status = null, busy = false;
  const load = async () => { status = await api('/api/cloudflare').catch(() => null); };
  onMount(load);

  async function forget() {
    busy = true;
    try { await apiPost('/api/cloudflare/token', { token: '' }); onInfo('Token apagado do painel. Para invalidá-lo, apague também na Cloudflare.'); await load(); }
    catch (e) { onError(e.message); }
    busy = false;
  }
</script>

{#if status?.available}
  <div class="panel vl-glass">
    <h3><Cloud size={16} /> Endereços na Cloudflare</h3>
    <p class="muted">Com um token da API, o painel cria o endereço de cada app no túnel deste servidor. Ele sempre mostra o que vai mudar e espera a sua confirmação.</p>
    {#if status.token}
      <div class="row"><span class="vl-badge vl-badge-green">Token salvo</span>
        <button class="vl-btn vl-btn-sm" type="button" disabled={busy} on:click={forget}>Apagar token</button></div>
    {:else}<CloudflareToken permissions={status.permissions} onSaved={() => { onInfo('Token da Cloudflare salvo.'); load(); }} />{/if}
  </div>
{/if}

<style>
  .panel { padding: 18px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; gap: 12px; }
  h3 { margin: 0; display: flex; align-items: center; gap: 8px; font-size: 15px; }
  .muted { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  .row { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
</style>
