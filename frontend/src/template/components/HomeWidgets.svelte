<script>
  // Widgets do Início, da conta de quem entrou. Adicionar, ordenar e remover ficam em WidgetsDialog.
  import { onDestroy, onMount } from 'svelte';
  import { SlidersHorizontal, Plus, Trash2, Maximize2, ArrowUpToLine } from 'lucide-svelte';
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
  import VikunjaWidget from '../../components/widgets/VikunjaWidget.svelte';
  import GithubWidget from '../../components/widgets/GithubWidget.svelte';
  import CountdownWidget from '../../components/widgets/CountdownWidget.svelte';

  const KINDS = { weather: WeatherWidget, notes: NotesWidget, clock: ClockWidget, countdown: CountdownWidget, feed: FeedWidget, minecraft: MinecraftWidget, trello: TrelloWidget, 'uptime-kuma': UptimeKumaWidget, calendar: CalendarWidget, github: GithubWidget, link: LinkWidget, tasks: TasksWidget, pomodoro: PomodoroWidget, image: ImageWidget, alerts: AlertsWidget, rates: RatesWidget, qrcode: QrWidget, vikunja: VikunjaWidget };
  // Uma leitura que falha zera data: sem isto, a nota sumiria enquanto a pessoa digita.
  let list = null;
  $: if ($widgets.data) list = $widgets.data.widgets;
  // Lista de tarefas duplicada: se há mais de uma e alguma tem tarefas, a vazia some da tela (continua na conta, em Organizar).
  $: shown = hideEmptyTaskDuplicates(list);
  function hideEmptyTaskDuplicates(all) {
    if (!all) return all;
    const tasks = all.filter((w) => w.kind === 'tasks');
    if (tasks.length < 2 || !tasks.some((w) => (w.items ?? []).length)) return all;
    return all.filter((w) => w.kind !== 'tasks' || (w.items ?? []).length);
  }

  // Reposicionar: entra com um toque longo (2 s) sobre o widget. Só nesse modo ele arrasta, para não
  // brigar com a digitação das notas e os cliques. Sai com "Pronto" ou Esc.
  const HOLD_MS = 2000;
  let arranging = false;
  let dragId = null;
  let saveError = '';
  let holdTimer = null;
  // Remover apaga o widget (e o texto de uma nota): o primeiro toque pede confirmação.
  let pendingRemove = null;
  // Menu do botão direito: { id, x, y } ou null.
  let menu = null;

  function startHold(event, id) {
    if (event.button !== 0 || arranging) return;
    if (event.target.closest('input, textarea, select, button, a, [contenteditable]')) return;
    cancelHold();
    holdTimer = setTimeout(() => {
      arranging = true;
      holdTimer = null;
      navigator.vibrate?.(15);
    }, HOLD_MS);
  }
  function cancelHold() {
    clearTimeout(holdTimer);
    holdTimer = null;
  }
  function stopArranging() {
    arranging = false;
    dragId = null;
    pendingRemove = null;
  }
  function onKey(event) {
    if (event.key !== 'Escape') return;
    if (menu) menu = null;
    else if (arranging) stopArranging();
  }
  function openMenu(event, id) {
    event.preventDefault();
    menu = { id, x: event.clientX, y: event.clientY };
  }
  function closeMenu() {
    menu = null;
    pendingRemove = null;
  }

  // Chamadas à conta: depois de cada uma, lê a lista de novo para mostrar o estado salvo.
  async function change(path, body, method = 'PUT') {
    saveError = '';
    try {
      await apiPost(path, body, method);
    } catch (e) {
      saveError = `Não foi possível salvar: ${e.message}`;
    }
    widgets.refresh();
  }
  // Alça de altura (modo de reposicionar): arrasta na vertical e salva ao soltar. Mín. 160 px, máx. 800.
  const MIN_H = 160, MAX_H = 800;
  let liveHeight = {}; // altura enquanto arrasta, por id
  function startResize(event, widget) {
    event.preventDefault();
    event.stopPropagation();
    const cell = event.currentTarget.parentElement;
    const startY = event.clientY;
    const startH = cell.offsetHeight;
    let last = startH;
    const move = (e) => {
      last = Math.min(MAX_H, Math.max(MIN_H, Math.round(startH + e.clientY - startY)));
      liveHeight = { ...liveHeight, [widget.id]: last };
    };
    const up = async () => {
      window.removeEventListener('pointermove', move);
      window.removeEventListener('pointerup', up);
      delete liveHeight[widget.id];
      liveHeight = { ...liveHeight };
      await change(`/api/widgets/${widget.id}/height`, { height: last });
    };
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', up);
  }
  function resetHeight(widget) {
    closeMenu();
    return change(`/api/widgets/${widget.id}/height`, { height: 0 });
  }
  function heightOf(widget) {
    return liveHeight[widget.id] ?? widget.height ?? 0;
  }

  function toggleWidth(widget) {
    closeMenu();
    return change(`/api/widgets/${widget.id}/span`, { span: (widget.span ?? 1) === 2 ? 1 : 2 });
  }
  function moveToTop(widget) {
    closeMenu();
    if (!list) return;
    const ids = [widget.id, ...list.map((w) => w.id).filter((id) => id !== widget.id)];
    return change('/api/widgets/order', { ids });
  }
  async function remove(widget) {
    if (pendingRemove !== widget.id) {
      pendingRemove = widget.id;
      return;
    }
    pendingRemove = null;
    closeMenu();
    await change(`/api/widgets/${widget.id}`, {}, 'DELETE');
  }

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
  onDestroy(cancelHold);
</script>

<svelte:window on:keydown={onKey} on:click={(e) => { if (menu && !e.target.closest('.widget-menu')) closeMenu(); }} />

{#if shown?.length}
  <div class="head">
    <h2>Widgets</h2>
    {#if arranging}<button type="button" class="done" on:click={stopArranging}>Pronto</button>{/if}
    <button type="button" on:click={() => widgetsDialog.set({})}><SlidersHorizontal size={14} /> Organizar</button>
  </div>
  {#if saveError}<p role="alert">{saveError}</p>{/if}
  <div class="widgets">
    {#each shown as widget (widget.id)}
      <div class="cell" class:full={widget.span === 2} class:arranging class:dragging={dragId === widget.id}
        class:sized={heightOf(widget) > 0} style={heightOf(widget) > 0 ? `height: ${heightOf(widget)}px` : undefined}
        draggable={arranging} role={arranging ? 'listitem' : undefined} aria-label={arranging ? 'Widget, arraste para trocar de lugar' : undefined}
        on:pointerdown={(e) => startHold(e, widget.id)} on:pointerup={cancelHold} on:pointerleave={cancelHold}
        on:pointermove={(e) => e.buttons === 0 && cancelHold()} on:contextmenu={(e) => openMenu(e, widget.id)}
        on:dragstart={() => (dragId = widget.id)} on:dragend={() => (dragId = null)}
        on:dragover|preventDefault on:drop|preventDefault={() => drop(widget.id)}>
        <svelte:component this={KINDS[widget.kind] ?? StatusWidget} {widget} />
        {#if arranging}
          <span class="resize" role="separator" aria-orientation="horizontal" aria-label="Alterar a altura do widget"
            on:pointerdown={(e) => startResize(e, widget)}></span>
          <button type="button" class="trash" class:confirm={pendingRemove === widget.id}
            aria-label={pendingRemove === widget.id ? 'Toque de novo para remover do Início' : 'Remover do Início'}
            on:click={() => remove(widget)}>
            {#if pendingRemove === widget.id}Remover{:else}<Trash2 size={15} />{/if}
          </button>
        {/if}
      </div>
    {/each}
  </div>
{#if menu && list}
  {@const target = list.find((w) => w.id === menu.id)}
  {#if target}
    <div class="widget-menu vl-overlay" role="menu" style="left: {Math.min(menu.x, window.innerWidth - 220)}px; top: {Math.min(menu.y, window.innerHeight - 180)}px">
      <button type="button" role="menuitem" on:click={() => toggleWidth(target)}><Maximize2 size={14} /> {(target.span ?? 1) === 2 ? 'Voltar a uma coluna' : 'Ocupar a linha inteira'}</button>
      {#if target.height}<button type="button" role="menuitem" on:click={() => resetHeight(target)}><Maximize2 size={14} /> Altura automática</button>{/if}
      {#if list[0]?.id !== target.id}<button type="button" role="menuitem" on:click={() => moveToTop(target)}><ArrowUpToLine size={14} /> Mover para o topo</button>{/if}
      <button type="button" role="menuitem" class="danger" on:click={() => remove(target)}><Trash2 size={14} /> {pendingRemove === target.id ? 'Confirmar remoção' : 'Remover do Início'}</button>
    </div>
  {/if}
{/if}
{:else if list}
  <button type="button" class="empty" on:click={() => widgetsDialog.set({})}><Plus size={15} /> Adicionar previsão do tempo ou bloco de notas</button>
{:else if $widgets.error}
  <p>Widgets indisponíveis: {$widgets.error}</p>
{/if}

<style>
  .head { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
  h2 { margin: 0; font-size: 16px; font-weight: 600; }
  .head button:not(.done) { display: inline-flex; align-items: center; gap: 5px; padding: 0; border: 0; background: none; color: var(--vl-text-muted); font: inherit; font-size: 13px; cursor: pointer; }
  .widgets { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(280px, 100%), 1fr)); gap: 14px; }
  /* Linha inteira: vale em qualquer largura, porque ocupa todas as colunas que houver. */
  .cell { display: flex; min-width: 0; }
  .cell > :global(*) { flex: 1; min-width: 0; }
  .cell.full { grid-column: 1 / -1; }
  .cell { position: relative; }
  .cell.arranging { cursor: grab; outline: 1px dashed var(--vl-border-strong); outline-offset: 4px; border-radius: 14px; }
  .cell.arranging :global(*) { pointer-events: none; }
  .cell.dragging { opacity: 0.5; }
  .cell.arranging .trash { pointer-events: auto; position: absolute; top: 8px; right: 8px; z-index: 2; min-height: 32px; min-width: 32px; display: grid; place-items: center; padding: 0 8px; border-radius: 10px; border: 1px solid var(--vl-border-strong); background: var(--vl-surface-solid); color: var(--vl-text); font: inherit; font-size: 12px; cursor: pointer; }
  .cell.arranging .trash.confirm { background: var(--vl-red); border-color: transparent; color: var(--vl-on-accent); }
  .head .done { color: var(--vl-accent-text); font-weight: 600; }
  .cell.sized { overflow: hidden; }
  .cell.sized > :global(*) { min-height: 0; overflow: auto; }
  .cell.arranging .resize { pointer-events: auto; position: absolute; left: 50%; bottom: 2px; z-index: 2; width: 48px; height: 10px; transform: translateX(-50%); border-radius: 6px; background: var(--vl-border-strong); cursor: ns-resize; touch-action: none; }
  .cell.arranging .resize:hover { background: var(--vl-accent); }
  .widget-menu { position: fixed; z-index: 50; display: flex; flex-direction: column; min-width: 200px; padding: 6px; border-radius: 12px; }
  .widget-menu button { display: flex; align-items: center; gap: 8px; padding: 9px 10px; border: 0; border-radius: 8px; background: none; color: var(--vl-text); font: inherit; font-size: 13px; text-align: left; cursor: pointer; }
  .widget-menu button:hover, .widget-menu button:focus-visible { background: var(--vl-surface-hover); }
  .widget-menu button.danger { color: var(--vl-red); }
  .empty { display: flex; align-items: center; justify-content: center; gap: 8px; width: 100%; padding: 12px; border: 1px dashed var(--vl-border-strong); border-radius: 14px; background: var(--vl-surface); color: var(--vl-text-muted); font: inherit; font-size: 13px; cursor: pointer; }
  .empty:hover { color: var(--vl-text); }
  p { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  :global(.mobile-shell) .head button { min-height: 44px; color: var(--vl-accent-text); }
  :global(.mobile-shell) .empty { min-height: 44px; }
</style>
