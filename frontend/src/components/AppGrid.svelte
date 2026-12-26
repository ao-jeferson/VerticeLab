<script>
  // Grade de apps com filtro por nome e por estado, e modo compacto para quem tem muitos.
  import { LayoutGrid, Link2, List } from 'lucide-svelte';
  import AppCard from './AppCard.svelte';
  import { prefs } from '../lib/prefs.js';
  import { me } from '../lib/live.js';
  import { shortcutForm } from '../template/store.js';
  import { filterApps } from '../lib/apps.js';
  export let apps;

  const FILTERS = [['todos', 'Todos'], ['running', 'Rodando'], ['stopped', 'Parados'], ['unresponsive', 'Não respondem'], ['external', 'Atalhos']];
  let query = '';
  let state = 'todos';

  $: compact = $prefs.compactApps;
  $: count = (id) => (id === 'todos' ? apps.length : apps.filter((a) => a.state === id).length);
  // Filtro que ficou vazio some da tela: volta para todos em vez de prender a lista vazia.
  $: if (state !== 'todos' && !count(state)) state = 'todos';
  $: shown = filterApps(apps, query, state);
</script>

<div class="tools">
  <input class="vl-input" type="search" placeholder="Filtrar apps" aria-label="Filtrar apps" bind:value={query} />
  <div class="chips" role="group" aria-label="Estado dos apps">
    {#each FILTERS as [id, label]}
      {#if id === 'todos' || count(id)}
        <button type="button" class="chip" class:active={state === id} aria-pressed={state === id} on:click={() => (state = id)}>{label} <span>{count(id)}</span></button>
      {/if}
    {/each}
  </div>
  {#if $me.data?.role === 'admin'}<button type="button" class="vl-btn vl-btn-sm" on:click={() => shortcutForm.set(true)}><Link2 size={14} /> Novo atalho</button>{/if}
  <button type="button" class="vl-btn vl-btn-sm" aria-pressed={!!compact} on:click={() => prefs.update((p) => ({ ...p, compactApps: !p.compactApps }))}>
    {#if compact}<LayoutGrid size={14} /> Cartões{:else}<List size={14} /> Compacto{/if}
  </button>
</div>

<div class="grid" class:compact>
  {#each shown as app (app.key)}
    <AppCard {app} {compact} />
  {:else}
    <p>Nenhum app encontrado com este filtro.</p>
  {/each}
</div>

<style>
  .tools { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
  .tools .vl-input { width: 220px; }
  .chips { display: flex; gap: 6px; flex-wrap: wrap; flex: 1; }
  .chip { padding: 6px 11px; border: 1px solid var(--vl-border); border-radius: 999px; background: var(--vl-surface); color: var(--vl-text-muted); font: inherit; font-size: 12.5px; cursor: pointer; }
  .chip span { font-variant-numeric: tabular-nums; }
  .chip.active { background: linear-gradient(var(--vl-accent-soft), var(--vl-accent-soft)), var(--vl-surface); color: var(--vl-accent-text); border-color: transparent; font-weight: 600; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(260px, 100%), 1fr)); gap: 14px; }
  .grid.compact { grid-template-columns: repeat(auto-fill, minmax(min(190px, 100%), 1fr)); gap: 8px; }
  p { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  /* No celular e na prévia do celular, onde a largura da janela não serve de medida. */
  :global(.mobile-shell) .tools .vl-input { flex: 1; width: auto; min-width: 0; }
  :global(.mobile-shell) .chips { order: 1; flex: 1 1 100%; }
  :global(.mobile-shell) .chip { min-height: 38px; }
</style>
