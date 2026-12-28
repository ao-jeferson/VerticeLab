<script>
  // Widgets do Início, da conta de quem entrou. Adicionar, ordenar e remover ficam em WidgetsDialog.
  import { onMount } from 'svelte';
  import { SlidersHorizontal, Plus } from 'lucide-svelte';
  import { widgets } from '../../lib/live.js';
  import { moveLocalWidgets } from '../../lib/prefs.js';
  import { widgetsDialog } from '../store.js';
  import NotesWidget from '../../components/widgets/NotesWidget.svelte';
  import StatusWidget from '../../components/widgets/StatusWidget.svelte';
  import WeatherWidget from '../../components/widgets/WeatherWidget.svelte';
  import ClockWidget from '../../components/widgets/ClockWidget.svelte';
  import CountdownWidget from '../../components/widgets/CountdownWidget.svelte';

  const KINDS = { weather: WeatherWidget, notes: NotesWidget, clock: ClockWidget, countdown: CountdownWidget };
  // Uma leitura que falha zera data: sem isto, a nota sumiria enquanto a pessoa digita.
  let list = null;
  $: if ($widgets.data) list = $widgets.data.widgets;

  onMount(async () => { if (await moveLocalWidgets()) widgets.refresh(); });
</script>

{#if list?.length}
  <div class="head">
    <h2>Widgets</h2>
    <button type="button" on:click={() => widgetsDialog.set({})}><SlidersHorizontal size={14} /> Organizar</button>
  </div>
  <div class="widgets">
    {#each list as widget (widget.id)}
      <div class="cell" class:full={widget.span === 2}>
        <svelte:component this={KINDS[widget.kind] ?? StatusWidget} {widget} />
      </div>
    {/each}
  </div>
{:else if list}
  <button type="button" class="empty" on:click={() => widgetsDialog.set({})}><Plus size={15} /> Adicionar previsão do tempo ou bloco de notas</button>
{:else if $widgets.error}
  <p>Widgets indisponíveis: {$widgets.error}</p>
{/if}

<style>
  .head { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
  h2 { margin: 0; font-size: 16px; font-weight: 600; }
  .head button { display: inline-flex; align-items: center; gap: 5px; padding: 0; border: 0; background: none; color: var(--vl-text-muted); font: inherit; font-size: 13px; cursor: pointer; }
  .widgets { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(280px, 100%), 1fr)); gap: 14px; }
  /* Linha inteira: vale em qualquer largura, porque ocupa todas as colunas que houver. */
  .cell { display: flex; min-width: 0; }
  .cell > :global(*) { flex: 1; min-width: 0; }
  .cell.full { grid-column: 1 / -1; }
  .empty { display: flex; align-items: center; justify-content: center; gap: 8px; width: 100%; padding: 12px; border: 1px dashed var(--vl-border-strong); border-radius: 14px; background: var(--vl-surface); color: var(--vl-text-muted); font: inherit; font-size: 13px; cursor: pointer; }
  .empty:hover { color: var(--vl-text); }
  p { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  :global(.mobile-shell) .head button { min-height: 44px; color: var(--vl-accent-text); }
  :global(.mobile-shell) .empty { min-height: 44px; }
</style>
