<script>
  // Últimas notícias de um feed RSS, Atom ou JSON Feed. O servidor busca e guarda por 15 minutos.
  import { onDestroy } from 'svelte';
  import { api } from '../../lib/api.js';
  import Loading from '../Loading.svelte';
  export let widget;

  const EVERY = 15 * 60 * 1000;
  let data = null;
  let error = '';
  let turn = 0;

  async function load() {
    const mine = ++turn;
    try {
      const fresh = await api(`/api/widgets/${widget.id}/feed`);
      if (mine === turn) { data = fresh; error = ''; }
    } catch (e) {
      if (mine === turn) error = e.message;
    }
  }

  load();
  const timer = setInterval(load, EVERY);
  onDestroy(() => { turn++; clearInterval(timer); });

  const when = (at) => (at ? new Date(at * 1000).toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit' }) : '');
</script>

<section class="widget vl-glass" aria-label={`Feed ${widget.title}`}>
  <header><strong>{widget.title}</strong></header>
  {#if data}
    <ol>
      {#each data.items as item}
        <li>
          {#if item.link}<a href={item.link} target="_blank" rel="noreferrer noopener">{item.title}</a>{:else}<span>{item.title}</span>{/if}
          {#if item.at}<small>{when(item.at)}</small>{/if}
        </li>
      {:else}
        <li class="muted">Nenhuma notícia no feed.</li>
      {/each}
    </ol>
  {:else if error}
    <p role="alert">{error}</p>
    <button type="button" class="vl-btn vl-btn-sm" on:click={load}>Tentar de novo</button>
  {:else}
    <Loading inline text="Lendo o feed…" />
  {/if}
</section>

<style>
  .widget { display: flex; flex-direction: column; gap: 10px; min-width: 0; padding: 16px; border-radius: 10px; }
  header { font-size: 14px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  ol { display: grid; gap: 8px; margin: 0; padding: 0; list-style: none; }
  li { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; min-width: 0; font-size: 13px; }
  a { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: inherit; }
  a:hover { text-decoration: underline; }
  small { flex: none; font-size: 12px; color: var(--vl-text-muted); }
  .muted, p { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  .widget > .vl-btn { align-self: flex-start; }
</style>
