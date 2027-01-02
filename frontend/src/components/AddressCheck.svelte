<script>
  // Testa se o endereço do app no domínio chega a este servidor. O container no ar não garante isso.
  import { onDestroy, onMount } from 'svelte';
  import { t } from '../lib/i18n.js';
  import { waitAddress } from '../lib/deploy.js';
  import CloudflareAddress from './CloudflareAddress.svelte';
  import Loading from './Loading.svelte';

  export let name;
  export let url = '';
  export let auto = false; // true logo depois de publicar: a Cloudflare recebe o endereço sozinha, se der
  export let patience = 0; // logo após instalar, a rota e o app levam alguns segundos para responder

  let result = null, busy = false, alive = true;
  onDestroy(() => (alive = false));
  onMount(() => test(patience));

  async function test(limit = 0) {
    busy = true;
    const r = await waitAddress(name, () => alive, { limit, tr: $t });
    if (alive) { result = r; busy = false; }
  }
</script>

{#if busy}
  <p class="muted"><Loading inline text={$t('st.address.testing')} /></p>
{:else if result && result.state !== 'none'}
  <div class="box {result.state === 'ok' ? 'ok' : 'warn'}" role={result.state === 'wrong' ? 'alert' : 'status'}>
    <p>
      {#if result.state === 'ok'}{$t('st.address.opensHere')}{:else}{result.message}{/if}
      <!-- Endereço que não chega aqui não vira link: ele abriria o app de outro servidor, ou um erro. -->
      {#if result.state !== 'wrong'}<a href={result.url || url} target="_blank" rel="noopener">{result.url || url}</a>{/if}
    </p>
    {#if result.state !== 'ok'}<button class="vl-btn vl-btn-sm" type="button" on:click={() => test()}>{$t('st.address.testAgain')}</button>{/if}
    {#if result.host}<CloudflareAddress host={result.host} auto={auto} onCreated={() => test(90000)} />{/if}
  </div>
{/if}

<style>
  p { margin: 0; overflow-wrap: anywhere; }
  .muted { font-size: 13px; color: var(--vl-text-muted); }
  .box { display: flex; flex-direction: column; align-items: flex-start; gap: 8px; padding: 10px 12px; border-radius: 10px; font-size: 13px; }
  .ok { background: linear-gradient(var(--vl-green-soft), var(--vl-green-soft)), var(--vl-surface); border: 1px solid var(--vl-green); }
  .warn { background: linear-gradient(var(--vl-amber-soft), var(--vl-amber-soft)), var(--vl-surface); border: 1px solid var(--vl-amber); }
  a { color: var(--vl-accent-text); text-decoration: underline; font-weight: 600; }
</style>
