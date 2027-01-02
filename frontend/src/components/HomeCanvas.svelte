<script>
  // [C23] Início customizável estilo Átrio/CasaOS: apps, widgets existentes
  // e pastas (os grupos de sempre) numa grade só. A ordem/largura fica na
  // conta (/api/home-layout, campo home). Editar é explícito (botão ou toque
  // longo no celular/PWA); arrastar vale com mouse e toque, e o teclado move
  // pelos botões de cada item. Clique no app respeita a abertura [C21].
  // Wallpaper/transparência [C14] são os globais: os cartões usam vl-glass
  // sobre o fundo do painel, sem forçar papel de parede.
  import { onDestroy, onMount } from 'svelte';
  import { ArrowLeft, ArrowRight, Check, Folder, FolderPlus, GripVertical, Maximize2, Minimize2, Pencil, Plus, Trash2 } from 'lucide-svelte';
  import AppCard from './AppCard.svelte';
  import SelfhIcon from '../template/components/SelfhIcon.svelte';
  import StatusWidget from './widgets/StatusWidget.svelte';
  import { t, locale } from '../lib/i18n.js';
  import { apiPost } from '../lib/api.js';
  import { widgets } from '../lib/live.js';
  import { prefs, toggleHidden } from '../lib/prefs.js';
  import { resolveAppsLayout } from '../lib/apps-view.js';
  import { addGroup, placeApp, removeGroup, renameGroup, sectionsFor } from '../lib/layout.js';
  import { homeLayout, layoutError, changeLayout, changeHomeItems, changeHomeBoards, loadLayout } from '../lib/home-layout.js';
  import { normalizeBoards, activeBoardOf, DEFAULT_BOARDS } from '../lib/home-boards.js';
  import HomeIntegrations from './HomeIntegrations.svelte';
  import { addHomeItem, buildCanvasItems, itemId, moveHomeItem, nudgeHomeItem, removeHomeItem, toggleHomeItemSpan } from '../lib/home-canvas.js';
  import { WIDGET_KINDS } from '../lib/widget-kinds.js';
  import { moveLocalWidgets } from '../lib/prefs.js';
  import { widgetsDialog } from '../template/store.js';

  export let apps = [];
  export let hiddenApps = [];

  let editing = false;
  let draft = null;
  let expandedFolder = null;
  let addingApp = false;
  let newFolderName = '';
  let renamingFolder = null;
  let renameText = '';
  let pendingRemoveWidget = null;
  let lastHidden = null;
  let saveError = '';
  let dragId = null;

  // Widgets: leitura que falha não apaga a lista da tela.
  let widgetList = null;
  $: if ($widgets.data) widgetList = $widgets.data.widgets;
  $: shownWidgets = hideEmptyTaskDuplicates(widgetList ?? []);
  function hideEmptyTaskDuplicates(all) {
    const tasks = all.filter((w) => w.kind === 'tasks');
    if (tasks.length < 2 || !tasks.some((w) => (w.items ?? []).length)) return all;
    return all.filter((w) => w.kind !== 'tasks' || (w.items ?? []).length);
  }

  $: layoutPref = resolveAppsLayout($prefs);
  $: cardVariant = layoutPref.mode === 'atrio' ? 'atrio' : 'tile';
  $: boards = normalizeBoards($homeLayout.home?.boards);
  $: board = activeBoardOf($homeLayout.home);
  $: allItems = draft ?? buildCanvasItems({ apps, widgets: shownWidgets, layout: $homeLayout, saved: $homeLayout.home?.items ?? [], board });
  $: items = allItems.filter((i) => (i.board || boards[0].id) === board);
  $: appByKey = new Map(apps.map((a) => [a.key, a]));
  $: widgetById = new Map(shownWidgets.map((w) => [String(w.id), w]));
  $: sections = sectionsFor(apps, $homeLayout);
  $: folderById = new Map(sections.slice(1).map((s) => [s.id, s]));

  onMount(async () => {
    loadLayout();
    if (await moveLocalWidgets()) widgets.refresh();
  });

  function saveItems(next) {
    // Salva o quadro atual sem apagar os outros quadros.
    const others = allItems.filter((i) => (i.board || boards[0].id) !== board);
    changeHomeItems([...others, ...next.map((i) => ({ ...i, board }))], boards, board);
    draft = null;
  }
  function pickBoard(id) { draft = null; changeHomeBoards(boards, id); }
  let newBoardName = '';
  function createBoard() {
    const name = newBoardName.trim(); if (!name || boards.length >= 12) return;
    const id = name.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[^a-z0-9]+/g, '').slice(0, 24) || newId();
    const unique = boards.some((b) => b.id === id) ? `${id}${newId().slice(0, 4)}` : id;
    changeHomeBoards([...boards, { id: unique, name }], unique); newBoardName = '';
  }
  function moveToBoard(item, target) {
    if (!target || target === board) return;
    changeHomeItems(allItems.map((i) => itemId(i) === itemId(item) ? { ...i, board: target } : i), boards, board); draft = null;
  }
  function stopEditing() {
    editing = false;
    pendingRemoveWidget = null;
    addingApp = false;
  }

  // Toque longo (celular/PWA) entra no Editar; clique curto continua abrindo.
  const HOLD_MS = 650;
  let holdTimer = null;
  let heldJustNow = false;
  function holdStart(event) {
    if (editing || event.button !== 0) return;
    if (event.target.closest('input, textarea, select, [contenteditable]')) return;
    clearTimeout(holdTimer);
    holdTimer = setTimeout(() => { editing = true; heldJustNow = true; navigator.vibrate?.(15); }, HOLD_MS);
  }
  function holdEnd() { clearTimeout(holdTimer); holdTimer = null; }
  function swallowAfterHold(event) {
    if (!heldJustNow) return;
    heldJustNow = false;
    event.preventDefault();
    event.stopPropagation();
  }
  onDestroy(holdEnd);

  // Arrastar no Editar com mouse ou toque: a alça captura o ponteiro e o
  // item troca de lugar ao passar sobre outro; soltar salva na conta.
  function dragStart(event, id) {
    event.preventDefault();
    dragId = id;
    draft = items;
    const move = (e) => {
      const el = document.elementFromPoint(e.clientX, e.clientY)?.closest('[data-canvas-id]');
      const target = el?.dataset.canvasId;
      if (target && target !== dragId) draft = moveHomeItem(draft, dragId, target);
    };
    const up = () => {
      window.removeEventListener('pointermove', move);
      window.removeEventListener('pointerup', up);
      window.removeEventListener('pointercancel', up);
      if (draft) saveItems(draft);
      dragId = null;
    };
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', up);
    window.addEventListener('pointercancel', up);
  }

  const nudge = (id, step) => saveItems(nudgeHomeItem(items, id, step));
  const toggleSpan = (item) => {
    saveItems(toggleHomeItemSpan(items, itemId(item)));
    if (item.kind === 'widget') {
      // Mantém a largura antiga do widget em sincronia com a grade.
      apiPost(`/api/widgets/${item.key}/span`, { span: item.span === 2 ? 1 : 2 }, 'PUT')
        .then(() => widgets.refresh())
        .catch((e) => { saveError = e.message; });
    }
  };

  function removeApp(app) {
    saveItems(removeHomeItem(items, `app:${app.key}`));
    toggleHidden(app.key);
    lastHidden = { key: app.key, name: app.name };
  }
  function undoHide() {
    if (!lastHidden) return;
    toggleHidden(lastHidden.key);
    saveItems(addHomeItem(items, { kind: 'app', key: lastHidden.key, span: 1 }));
    lastHidden = null;
  }
  function addApp(app) {
    toggleHidden(app.key);
    saveItems(addHomeItem(items, { kind: 'app', key: app.key, span: 1 }));
    addingApp = false;
  }

  async function removeWidget(widget) {
    if (pendingRemoveWidget !== widget.id) { pendingRemoveWidget = widget.id; return; }
    pendingRemoveWidget = null;
    saveItems(removeHomeItem(items, `widget:${widget.id}`));
    try {
      await apiPost(`/api/widgets/${widget.id}`, {}, 'DELETE');
      saveError = '';
    } catch (e) { saveError = e.message; }
    widgets.refresh();
  }

  // Altura do widget: arrastar a borda de baixo no Editar (API existente).
  let liveHeight = {};
  function startResize(event, widget) {
    event.preventDefault();
    event.stopPropagation();
    const cell = event.currentTarget.closest('.canvas-item');
    const startY = event.clientY;
    const startH = cell.offsetHeight;
    let last = startH;
    const move = (e) => {
      last = Math.min(800, Math.max(160, Math.round(startH + e.clientY - startY)));
      liveHeight = { ...liveHeight, [widget.id]: last };
    };
    const up = async () => {
      window.removeEventListener('pointermove', move);
      window.removeEventListener('pointerup', up);
      delete liveHeight[widget.id];
      liveHeight = { ...liveHeight };
      try { await apiPost(`/api/widgets/${widget.id}/height`, { height: last }, 'PUT'); }
      catch (e) { saveError = e.message; }
      widgets.refresh();
    };
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', up);
  }
  const heightOf = (w) => liveHeight[w.id] ?? w.height ?? 0;

  const newId = () => Math.random().toString(36).slice(2, 10).padEnd(6, '0');
  function createFolder() {
    const name = newFolderName.trim();
    if (!name) return;
    const id = newId();
    changeLayout({ ...addGroup($homeLayout, name, id), home: { items: [...allItems.filter((i)=>(i.board||boards[0].id)!==board), ...addHomeItem(items, { kind: 'group', key: id, span: 1, board })], boards, activeBoard: board } });
    draft = null;
    newFolderName = '';
  }
  function deleteFolder(folder) {
    // Apagar a pasta devolve os apps para a grade, soltos.
    const loose = folder.apps.map((a) => ({ kind: 'app', key: a.key, span: 1 }));
    let next = removeHomeItem(items, `group:${folder.id}`);
    for (const item of loose) next = addHomeItem(next, item);
    changeLayout({ ...removeGroup($homeLayout, folder.id), home: { items: [...allItems.filter((i)=>(i.board||boards[0].id)!==board), ...next.map((i)=>({ ...i, board }))], boards, activeBoard: board } });
    draft = null;
    if (expandedFolder === folder.id) expandedFolder = null;
  }
  function finishRename(folder) {
    const name = renameText.trim();
    if (name && name !== folder.name) changeLayout({ ...renameGroup($homeLayout, folder.id, name), home: { items: allItems, boards, activeBoard: board } });
    renamingFolder = null;
  }
  // Mover app solto para uma pasta (ou tirar da pasta, na lista expandida).
  function moveAppToFolder(app, groupId) {
    let next = removeHomeItem(items, `app:${app.key}`);
    if (!groupId) next = addHomeItem(next, { kind: 'app', key: app.key, span: 1 });
    else next = addHomeItem(next, { kind: 'group', key: groupId, span: 1 });
    changeLayout({ ...placeApp($homeLayout, app.key, groupId, null), home: { items: [...allItems.filter((i)=>(i.board||boards[0].id)!==board), ...next.map((i)=>({ ...i, board }))], boards, activeBoard: board } });
    draft = null;
  }

  // Quadro padrão ainda com o nome de fábrica acompanha o idioma da conta; nome trocado pela pessoa fica.
  const boardLabel = (b) => { const d = DEFAULT_BOARDS.find((x) => x.id === b?.id && x.name === b?.name); return d ? $t(d.nameKey) : b?.name; };
  const labelOf = (item) => item.kind === 'app' ? (appByKey.get(item.key)?.name ?? item.key)
    : item.kind === 'group' ? (folderById.get(item.key)?.name ?? item.key)
    : (widgetById.get(item.key)?.title || widgetById.get(item.key)?.kind || item.key);
</script>

<div class="boards" role="tablist" aria-label={$t('home.board')}>
  {#each boards as b (b.id)}<button type="button" role="tab" aria-selected={board === b.id} class="board-chip" class:sel={board === b.id} on:click={() => pickBoard(b.id)}>{boardLabel(b)}</button>{/each}
  {#if editing}<form class="new-board" on:submit|preventDefault={createBoard}><input class="vl-input" maxlength="40" placeholder={$t('home.newBoard')} aria-label={$t('home.newBoard')} bind:value={newBoardName} /><button class="vl-btn vl-btn-sm" disabled={!newBoardName.trim()}><Plus size={14} /> {$t('home.board')}</button></form>{/if}
</div>
<HomeIntegrations {apps} />
<div class="canvas-head">
  <h2>{$t('home.canvas')} · {boardLabel(boards.find((b) => b.id === board))}</h2>
  {#if editing}
    <button type="button" class="vl-btn vl-btn-sm" on:click={() => widgetsDialog.set({})}><Plus size={14} /> {$t('home.addWidget')}</button>
    <button type="button" class="vl-btn vl-btn-sm" aria-pressed={addingApp} on:click={() => (addingApp = !addingApp)}><Plus size={14} /> {$t('home.addApp')}</button>
    <button type="button" class="vl-btn vl-btn-sm vl-btn-primary" on:click={stopEditing}><Check size={14} /> {$t('common.done')}</button>
  {:else}
    <button type="button" class="vl-btn vl-btn-sm" on:click={() => (editing = true)}><Pencil size={14} /> {$t('home.edit')}</button>
  {/if}
</div>
{#if editing}
  <p class="help">{$t('home.canvasHelp')}</p>
  <form class="new-folder" on:submit|preventDefault={createFolder}>
    <input class="vl-input" type="text" maxlength="40" placeholder={$t('grid.groupName')} aria-label={$t('home.newFolder')} bind:value={newFolderName} />
    <button type="submit" class="vl-btn vl-btn-sm" disabled={!newFolderName.trim()}><FolderPlus size={14} /> {$t('home.newFolder')}</button>
  </form>
  {#if addingApp}
    <div class="add-apps" role="group" aria-label={$t('home.addApp')}>
      {#each hiddenApps as app (app.key)}
        <button type="button" class="chip" on:click={() => addApp(app)}><Plus size={13} /> {app.name}</button>
      {:else}
        <p>{$t('home.noHiddenApps')}</p>
      {/each}
    </div>
  {/if}
{/if}
{#if lastHidden}
  <p class="undo-bar" role="status"><strong>{lastHidden.name}</strong> {$t('grid.hiddenMsg')}
    <button type="button" class="vl-btn vl-btn-sm" on:click={undoHide}>{$t('grid.undo')}</button>
    <button type="button" class="vl-btn vl-btn-sm" on:click={() => (lastHidden = null)}>OK</button>
  </p>
{/if}
{#if $layoutError}<p class="error" role="alert">{$layoutError}</p>{/if}
{#if saveError}<p class="error" role="alert">{saveError}</p>{/if}
{#if $widgets.error && !widgetList}<p class="error" role="alert">{$t('home.widgetsUnavailable')}: {$widgets.error}</p>{/if}

{#if items.length}
  <div class="canvas size-{layoutPref.size}" class:editing>
    {#each items as item, i (itemId(item))}
      {@const id = itemId(item)}
      <div class="canvas-item" class:wide={item.span === 2} class:dragging={dragId === id}
        data-canvas-id={id} role="group" aria-label={labelOf(item)}
        on:pointerdown={holdStart} on:pointerup={holdEnd} on:pointerleave={holdEnd}
        on:pointermove={(e) => e.buttons === 0 && holdEnd()} on:click|capture={swallowAfterHold}>
        {#if item.kind === 'app' && appByKey.get(item.key)}
          <AppCard app={appByKey.get(item.key)} variant={cardVariant} size={layoutPref.size}
            showDomain={layoutPref.showDomain} showState={layoutPref.showState} showDescription={layoutPref.showDescription} />
        {:else if item.kind === 'widget' && widgetById.get(item.key)}
          {@const widget = widgetById.get(item.key)}
          <div class="widget-cell" class:sized={heightOf(widget) > 0}
            style={heightOf(widget) > 0 ? `height: ${heightOf(widget)}px` : undefined}>
            <svelte:component this={WIDGET_KINDS[widget.kind] ?? StatusWidget} {widget} />
          </div>
          {#if editing}
            <span class="resize" role="separator" aria-orientation="horizontal" aria-label={$t('home.resizeHeight')}
              on:pointerdown={(e) => startResize(e, widget)}></span>
          {/if}
        {:else if item.kind === 'group' && folderById.get(item.key)}
          {@const folder = folderById.get(item.key)}
          <button type="button" class="folder vl-glass" aria-expanded={expandedFolder === folder.id}
            on:click={() => { if (!editing) expandedFolder = expandedFolder === folder.id ? null : folder.id; }}>
            <span class="folder-icons">
              {#each folder.apps.slice(0, 4) as app (app.key)}<SelfhIcon slug={app.icon} alt="" size={26} />{/each}
              {#if !folder.apps.length}<Folder size={34} />{/if}
            </span>
            <strong>{folder.name}</strong>
            <small>{folder.apps.length.toLocaleString($locale)} {folder.apps.length === 1 ? $t('home.appOne') : $t('home.apps')}</small>
          </button>
        {/if}
        {#if editing}
          <div class="item-tools">
            <button type="button" class="tool drag" aria-label={`${$t('home.drag')} ${labelOf(item)}`}
              on:pointerdown={(e) => dragStart(e, id)}><GripVertical size={15} /></button>
            <button type="button" class="tool" aria-label={`${$t('home.moveBefore')} ${labelOf(item)}`} disabled={i === 0}
              on:click={() => nudge(id, -1)}><ArrowLeft size={15} /></button>
            <button type="button" class="tool" aria-label={`${$t('home.moveAfter')} ${labelOf(item)}`} disabled={i === items.length - 1}
              on:click={() => nudge(id, 1)}><ArrowRight size={15} /></button>
            <button type="button" class="tool" aria-label={`${item.span === 2 ? $t('home.narrow') : $t('home.widen')} ${labelOf(item)}`}
              on:click={() => toggleSpan(item)}>{#if item.span === 2}<Minimize2 size={15} />{:else}<Maximize2 size={15} />{/if}</button>
            {#if item.kind === 'app' && appByKey.get(item.key)}
              <select class="vl-input folder-select" aria-label={`${$t('home.toFolder')} ${labelOf(item)}`} value=""
                on:change={(e) => e.currentTarget.value && moveAppToFolder(appByKey.get(item.key), e.currentTarget.value)}>
                <option value="">{$t('home.toFolder')}…</option>
                {#each $homeLayout.groups as g (g.id)}<option value={g.id}>{g.name}</option>{/each}
              </select>
              <select class="vl-input folder-select" aria-label={$t('hm.moveToBoard').replace('{name}', labelOf(item))} value="" on:change={(e) => moveToBoard(item, e.currentTarget.value)}>
                <option value="">{$t('hm.boardEllipsis')}</option>{#each boards.filter((b) => b.id !== board) as b (b.id)}<option value={b.id}>{boardLabel(b)}</option>{/each}
              </select>
              <button type="button" class="tool danger" aria-label={`${$t('home.removeFromHome')} ${labelOf(item)}`}
                on:click={() => removeApp(appByKey.get(item.key))}><Trash2 size={15} /></button>
            {:else if item.kind === 'widget' && widgetById.get(item.key)}
              <select class="vl-input folder-select" aria-label={$t('hm.moveToBoard').replace('{name}', labelOf(item))} value="" on:change={(e) => moveToBoard(item, e.currentTarget.value)}>
                <option value="">{$t('hm.boardEllipsis')}</option>{#each boards.filter((b) => b.id !== board) as b (b.id)}<option value={b.id}>{boardLabel(b)}</option>{/each}
              </select>
              <button type="button" class="tool danger" class:confirm={pendingRemoveWidget === widgetById.get(item.key).id}
                aria-label={`${$t('home.removeFromHome')} ${labelOf(item)}`}
                on:click={() => removeWidget(widgetById.get(item.key))}>
                {#if pendingRemoveWidget === widgetById.get(item.key).id}{$t('home.confirmRemove')}{:else}<Trash2 size={15} />{/if}
              </button>
            {:else if item.kind === 'group' && folderById.get(item.key)}
              {@const folder = folderById.get(item.key)}
              {#if renamingFolder === folder.id}
                <input class="vl-input rename" type="text" maxlength="40" aria-label={$t('home.renameFolder')}
                  bind:value={renameText} on:blur={() => finishRename(folder)}
                  on:keydown={(e) => { if (e.key === 'Enter') e.currentTarget.blur(); if (e.key === 'Escape') renamingFolder = null; }} />
              {:else}
                <button type="button" class="tool" aria-label={`${$t('home.renameFolder')} ${folder.name}`}
                  on:click={() => { renamingFolder = folder.id; renameText = folder.name; }}><Pencil size={15} /></button>
              {/if}
              <button type="button" class="tool danger" aria-label={`${$t('home.deleteFolder')} ${folder.name}`}
                on:click={() => deleteFolder(folder)}><Trash2 size={15} /></button>
            {/if}
          </div>
        {/if}
      </div>
    {/each}
  </div>
  {#if expandedFolder && folderById.get(expandedFolder)}
    {@const folder = folderById.get(expandedFolder)}
    <section class="folder-open" aria-label={folder.name}>
      <div class="canvas-head">
        <h3><Folder size={16} /> {folder.name}</h3>
        <button type="button" class="vl-btn vl-btn-sm" on:click={() => (expandedFolder = null)}>{$t('common.done')}</button>
      </div>
      {#if folder.apps.length}
        <div class="canvas size-{layoutPref.size}">
          {#each folder.apps as app (app.key)}
            <div class="canvas-item">
              <AppCard {app} variant={cardVariant} size={layoutPref.size}
                showDomain={layoutPref.showDomain} showState={layoutPref.showState} showDescription={layoutPref.showDescription} />
              {#if editing}
                <div class="item-tools">
                  <button type="button" class="tool wide-tool" on:click={() => moveAppToFolder(app, null)}>{$t('home.outOfFolder')}</button>
                </div>
              {/if}
            </div>
          {/each}
        </div>
      {:else}
        <p class="help">{$t('grid.dropHere')}</p>
      {/if}
    </section>
  {/if}
{:else}
  <p class="help">{$t('home.canvasEmpty')}</p>
{/if}
<svelte:window on:keydown={(e) => { if (e.key === 'Escape' && editing) stopEditing(); }} />

<style>
  .boards{display:flex;gap:7px;flex-wrap:wrap;align-items:center}.board-chip{min-height:40px;padding:7px 14px;border:1px solid var(--vl-border);border-radius:999px;background:var(--vl-surface);color:var(--vl-text);font:inherit;font-size:13px;font-weight:600;cursor:pointer;transition:transform .18s ease,background .18s ease}.board-chip:hover{transform:translateY(-1px)}.board-chip.sel{background:var(--vl-accent);border-color:transparent;color:var(--vl-on-accent,#fff)}.new-board{display:flex;gap:6px}.new-board .vl-input{width:150px;min-height:40px}@media(prefers-reduced-motion:reduce){.board-chip{transition:none}}
  .canvas-head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .canvas-head h2 { margin: 0; font-size: 16px; font-weight: 600; flex: 1; min-width: 0; }
  .canvas-head h3 { margin: 0; display: inline-flex; align-items: center; gap: 7px; font-size: 15px; flex: 1; }
  .help { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  .error { margin: 0; font-size: 13px; color: var(--vl-red); overflow-wrap: anywhere; }
  .new-folder { display: flex; gap: 8px; flex-wrap: wrap; }
  .new-folder .vl-input { width: 220px; }
  .add-apps { display: flex; gap: 6px; flex-wrap: wrap; }
  .chip { display: inline-flex; align-items: center; gap: 5px; min-height: 36px; padding: 6px 11px; border: 1px solid var(--vl-border); border-radius: 999px; background: var(--vl-surface); color: var(--vl-text); font: inherit; font-size: 13px; cursor: pointer; }
  .undo-bar { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin: 0; padding: 10px 14px; border: 1px solid var(--vl-border); border-radius: 10px; background: var(--vl-surface); font-size: 13px; }
  /* Grade Átrio/CasaOS sobre o fundo global (wallpaper/transparência [C14]). */
  .canvas { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(168px, 100%), 1fr)); gap: 12px; }
  .canvas.size-pequeno { grid-template-columns: repeat(auto-fill, minmax(min(132px, 100%), 1fr)); }
  .canvas.size-grande { grid-template-columns: repeat(auto-fill, minmax(min(210px, 100%), 1fr)); }
  .canvas-item { position: relative; display: flex; flex-direction: column; gap: 6px; min-width: 0; }
  .canvas-item.wide { grid-column: span 2; }
  @media (max-width: 420px) { .canvas-item.wide { grid-column: 1 / -1; } }
  .canvas-item > :global(article), .canvas-item > .folder { flex: 1; }
  .canvas.editing .canvas-item { outline: 1px dashed var(--vl-border-strong); outline-offset: 3px; border-radius: 10px; }
  .canvas-item.dragging { opacity: 0.55; }
  .widget-cell { display: flex; flex: 1; min-width: 0; }
  .widget-cell > :global(*) { flex: 1; min-width: 0; }
  .widget-cell.sized { overflow: hidden; }
  .widget-cell.sized > :global(*) { min-height: 0; overflow: auto; }
  .resize { position: absolute; left: 50%; bottom: 34px; z-index: 2; width: 48px; height: 10px; transform: translateX(-50%); border-radius: 6px; background: var(--vl-border-strong); cursor: ns-resize; touch-action: none; }
  .folder { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 6px; width: 100%; height: 100%; min-height: 132px; padding: 16px 10px; border-radius: 10px; color: inherit; font: inherit; cursor: pointer; text-align: center; }
  .folder-icons { display: grid; grid-template-columns: repeat(2, 30px); gap: 6px; place-items: center; min-height: 62px; align-content: center; }
  .folder strong { font-size: 15px; overflow-wrap: anywhere; }
  .folder small { font-size: 12px; color: var(--vl-text-muted); }
  .folder-open { display: flex; flex-direction: column; gap: 10px; padding: 14px; border: 1px solid var(--vl-border); border-radius: 10px; }
  .item-tools { display: flex; align-items: center; gap: 5px; flex-wrap: wrap; }
  .tool { display: inline-grid; place-items: center; min-width: 34px; min-height: 34px; padding: 0 7px; border: 1px solid var(--vl-border); border-radius: 9px; background: var(--vl-surface); color: var(--vl-text-muted); font: inherit; font-size: 12px; cursor: pointer; }
  .tool:hover:not(:disabled), .tool:focus-visible { color: var(--vl-text); background: var(--vl-surface-hover); }
  .tool:disabled { opacity: 0.4; cursor: default; }
  .tool.drag { cursor: grab; touch-action: none; }
  .tool.danger:hover { color: var(--vl-red); }
  .tool.confirm { background: var(--vl-red); border-color: transparent; color: var(--vl-on-accent); }
  .tool.wide-tool { padding: 0 10px; }
  .folder-select { flex: 1 1 110px; min-width: 110px; width: auto; min-height: 34px; }
  .rename { flex: 1 1 120px; min-width: 120px; width: auto; }
  :global(.mobile-shell) .tool { min-width: 44px; min-height: 44px; }
  :global(.mobile-shell) .chip, :global(.mobile-shell) .folder-select { min-height: 44px; }
  :global(.mobile-shell) .canvas-head .vl-btn { min-height: 44px; }
</style>
