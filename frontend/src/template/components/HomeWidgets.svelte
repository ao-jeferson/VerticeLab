<script>
  // Widgets do Início, da conta de quem entrou. Adicionar, ordenar e remover ficam em WidgetsDialog.
  import { onMount } from 'svelte';
  import { GripVertical, SlidersHorizontal, Plus } from 'lucide-svelte';
  import { widgets } from '../../lib/live.js';
  import { apiPost } from '../../lib/api.js';
  import { moveLocalWidgets } from '../../lib/prefs.js';
  import { widgetsDialog } from '../store.js';
  import NotesWidget from '../../components/widgets/NotesWidget.svelte';
  import StatusWidget from '../../components/widgets/StatusWidget.svelte';
  import WeatherWidget from '../../components/widgets/WeatherWidget.svelte';
  import ClockWidget from '../../components/widgets/ClockWidget.svelte';
  import FeedWidget from '../../components/widgets/FeedWidget.svelte';
  import MinecraftWidget from '../../components/widgets/MinecraftWidget.svelte';
  import TrelloWidget from '../../components/widgets/TrelloWidget.svelte';
  import UptimeKumaWidget from '../../components/widgets/UptimeKumaWidget.svelte';
  import CalendarWidget from '../../components/widgets/CalendarWidget.svelte';
  import LinkWidget from '../../components/widgets/LinkWidget.svelte';
  import TasksWidget from '../../components/widgets/TasksWidget.svelte';
  import PomodoroWidget from '../../components/widgets/PomodoroWidget.svelte';
  import ImageWidget from '../../components/widgets/ImageWidget.svelte';
  import AlertsWidget from '../../components/widgets/AlertsWidget.svelte';
  import RatesWidget from '../../components/widgets/RatesWidget.svelte';
  import QrWidget from '../../components/widgets/QrWidget.svelte';
  import GithubWidget from '../../components/widgets/GithubWidget.svelte';
  import CountdownWidget from '../../components/widgets/CountdownWidget.svelte';

  const KINDS = { weather: WeatherWidget, notes: NotesWidget, clock: ClockWidget, countdown: CountdownWidget, feed: FeedWidget, minecraft: MinecraftWidget, trello: TrelloWidget, 'uptime-kuma': UptimeKumaWidget, calendar: CalendarWidget, github: GithubWidget, link: LinkWidget, tasks: TasksWidget, pomodoro: PomodoroWidget, image: ImageWidget, alerts: AlertsWidget, rates: RatesWidget, qrcode: QrWidget };
  // Uma leitura que falha zera data: sem isto, a nota sumiria enquanto a pessoa digita.
  let list = null;
  $: if ($widgets.data) list = $widgets.data.widgets;

  // Arrastar: só com o modo ligado, para não brigar com a digitação das notas e os cliques nos widgets.
  let arranging = false;
  let dragId = null;
  let saveError = '';

  // Põe o widget arrastado no lugar do alvo e salva a ordem na conta.
  async function drop(targetId) {
    if (!dragId || dragId === targetId || !list) return;
    const ids = list.map((w) => w.id);
    const from = ids.indexOf(dragId);
    const to = ids.indexOf(targetId);
    dragId = null;
    if (from < 0 || to < 0) return;
    ids.splice(to, 0, ids.splice(from, 1)[0]);
    list = ids.map((id) => list.find((w) => w.id === id));
    try {
      await apiPost('/api/widgets/order', { ids }, 'PUT');
      saveError = '';
    } catch (e) {
      saveError = `Não foi possível salvar a ordem: ${e.message}`;
    }
    widgets.refresh();
  }

  onMount(async () => { if (await moveLocalWidgets()) widgets.refresh(); });
</script>

{#if list?.length}
  <div class="head">
    <h2>Widgets</h2>
    <button type="button" aria-pressed={arranging} on:click={() => (arranging = !arranging)}><GripVertical size={14} /> {arranging ? 'Pronto' : 'Arrastar'}</button>
    <button type="button" on:click={() => widgetsDialog.set({})}><SlidersHorizontal size={14} /> Organizar</button>
  </div>
  {#if saveError}<p role="alert">{saveError}</p>{/if}
  <div class="widgets">
    {#each list as widget (widget.id)}
      <div class="cell" class:full={widget.span === 2} class:arranging class:dragging={dragId === widget.id}
        draggable={arranging} role={arranging ? 'listitem' : undefined} aria-label={arranging ? 'Widget, arraste para trocar de lugar' : undefined}
        on:dragstart={() => (dragId = widget.id)} on:dragend={() => (dragId = null)}
        on:dragover|preventDefault on:drop|preventDefault={() => drop(widget.id)}>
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
  .cell.arranging { cursor: grab; outline: 1px dashed var(--vl-border-strong); outline-offset: 4px; border-radius: 14px; }
  .cell.arranging :global(*) { pointer-events: none; }
  .cell.dragging { opacity: 0.5; }
  .empty { display: flex; align-items: center; justify-content: center; gap: 8px; width: 100%; padding: 12px; border: 1px dashed var(--vl-border-strong); border-radius: 14px; background: var(--vl-surface); color: var(--vl-text-muted); font: inherit; font-size: 13px; cursor: pointer; }
  .empty:hover { color: var(--vl-text); }
  p { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  :global(.mobile-shell) .head button { min-height: 44px; color: var(--vl-accent-text); }
  :global(.mobile-shell) .empty { min-height: 44px; }
</style>
