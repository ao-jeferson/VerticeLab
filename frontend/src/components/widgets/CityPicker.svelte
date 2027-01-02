<script>
  import { api } from '../../lib/api.js';
  import { t } from '../../lib/i18n.js';
  import Loading from '../Loading.svelte';
  export let onPick;
  export let busy = false;

  let query = '';
  let places = null;
  let error = '';
  let loading = false;

  async function search() {
    loading = true; error = ''; places = null;
    try { places = (await api(`/api/widgets/places?q=${encodeURIComponent(query.trim())}`)).places; } catch (e) { error = e.message; }
    loading = false;
  }
</script>

<form on:submit|preventDefault={search}>
  <!-- svelte-ignore a11y-autofocus -->
  <input class="vl-input" type="search" autofocus maxlength="100" placeholder={$t('hm.w.city.name')} aria-label={$t('hm.w.city.name')} bind:value={query} />
  <button class="vl-btn vl-btn-primary" disabled={loading || query.trim().length < 2}>{#if loading}<Loading inline text={$t('hm.w.city.searching')} />{:else}{$t('hm.w.city.search')}{/if}</button>
</form>
{#if error}<p class="error" role="alert">{error}</p>{/if}
{#if places}
  <ul>
    {#each places as p}
      <li><button type="button" class="vl-btn" disabled={busy} on:click={() => onPick(p)}><b>{p.name}</b> <span>{p.region}</span></button></li>
    {:else}
      <li><p>{$t('hm.w.city.none')}</p></li>
    {/each}
  </ul>
{/if}

<style>
  form { display: flex; gap: 8px; }
  form input { flex: 1; min-width: 0; }
  ul { display: flex; flex-direction: column; gap: 6px; margin: 10px 0 0; padding: 0; list-style: none; }
  li button { width: 100%; justify-content: flex-start; flex-wrap: wrap; text-align: left; }
  li span, p { color: var(--vl-text-muted); font-size: 13px; }
  p { margin: 8px 0 0; }
  .error { color: var(--vl-red); }
  /* Abaixo de 16px o iPhone aproxima a tela ao tocar no campo. A janela abre fora de .mobile-shell. */
  @media (max-width: 760px) { form input { font-size: 16px; } }
</style>
