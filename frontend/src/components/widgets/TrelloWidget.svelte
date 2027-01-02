<script>
  // Cartões de uma lista do Trello. O servidor busca e guarda por 5 minutos; a chave não chega ao navegador.
  import { onDestroy } from 'svelte';
  import { api } from '../../lib/api.js';
  import { t, locale } from '../../lib/i18n.js';
  import Loading from '../Loading.svelte';
  export let widget;

  const EVERY = 5 * 60 * 1000;
  let data = null;
  let error = '';
  let turn = 0;

  async function load() {
    const mine = ++turn;
    try {
      const fresh = await api(`/api/widgets/${widget.id}/trello`);
      if (mine === turn) { data = fresh; error = ''; }
    } catch (e) {
      if (mine === turn) error = e.message;
    }
  }

  $: if (widget.id) { data = null; load(); }
  const timer = setInterval(load, EVERY);
  onDestroy(() => { turn++; clearInterval(timer); });
</script>

<section class="widget vl-glass" aria-label={widget.title}>
  <div class="name">{widget.title}</div>
  {#if error}
    <p class="error" role="alert">{error}</p>
  {:else if !data}
    <Loading />
  {:else if !data.cards.length}
    <p class="muted">{$t('hm.w.trello.none')}</p>
  {:else}
    <ul>
      {#each data.cards as card}
        <li class:done={card.done}>
          {#if card.url}<a href={card.url} target="_blank" rel="noreferrer">{card.name}</a>{:else}{card.name}{/if}
          {#if card.due}<small>{new Date(card.due).toLocaleDateString($locale)}</small>{/if}
        </li>
      {/each}
    </ul>
    {#if data.total > data.cards.length}<small class="muted">{$t('hm.w.trello.showing').replace('{shown}', data.cards.length.toLocaleString($locale)).replace('{total}', Number(data.total).toLocaleString($locale))}</small>{/if}
  {/if}
</section>

<style>
  .widget { display: flex; flex-direction: column; gap: 8px; min-width: 0; padding: 16px; border-radius: 10px; }
  .name { font-size: 15px; font-weight: 600; overflow-wrap: anywhere; }
  ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 6px; }
  li { display: flex; justify-content: space-between; gap: 8px; font-size: 14px; overflow-wrap: anywhere; }
  li.done { text-decoration: line-through; color: var(--vl-text-muted); }
  li small { white-space: nowrap; color: var(--vl-text-muted); }
  a { color: inherit; }
  .muted { font-size: 13px; color: var(--vl-text-muted); margin: 0; }
  .error { font-size: 13px; color: var(--vl-danger, #c0392b); margin: 0; }
</style>
