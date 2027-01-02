<script>
  import { t } from '../lib/i18n.js';
  // Grade de apps com filtro por nome e estado, modo compacto e grupos (containers com nome).
  // Organizar: arrastar cards entre grupos e reordenar grupos; setas e campo Grupo servem ao teclado.
  import { onMount } from 'svelte';
  import { ArrowDown, ArrowUp, ChevronDown, ChevronRight, FolderPlus, Grid2x2, GripVertical, LayoutGrid, Link2, List, Pencil, Rows3, SlidersHorizontal, Trash2 } from 'lucide-svelte';
  import AppCard from './AppCard.svelte';
  import { prefs, toggleCollapsed, toggleHidden, togglePinnedApp } from '../lib/prefs.js';
  import { openAppPanel } from '../template/store.js';
  import { me } from '../lib/live.js';
  import { shortcutForm } from '../template/store.js';
  import { filterApps, isHidden } from '../lib/apps.js';
  import { APPS_LAYOUTS, APPS_SIZES, flattenSections, resolveAppsLayout, variantForMode, withAppsLayout } from '../lib/apps-view.js';
  import { addGroup, groupOf, moveGroup, nudgeGroup, nudgeInSection, placeApp, removeGroup, renameGroup, sectionsFor } from '../lib/layout.js';
  import { homeLayout, layoutError, changeLayout, loadLayout } from '../lib/home-layout.js';
  import { isPinned, withPinnedSection } from '../lib/pinned.js';
  export let apps;
  // Início usa sempre o modo compacto, para caber sem rolar; a tela de Apps segue a preferência.
  export let forceCompact = false;

  const FILTERS = [['todos', $t('filter.all')], ['running', $t('status.running')], ['stopped', $t('filter.stopped')], ['unresponsive', $t('filter.unresponsive')], ['update', $t('filter.update')], ['external', $t('filter.shortcuts')]];
  let query = '';
  let state = 'todos';
  // [C15][C16] Acessórios e escondidos ficam fora da lista principal; os chips
  // com contador revelam. Busca pelo nome também revela, para nada sumir de vez.
  let showAccessories = false;
  let showHidden = false;
  let lastHidden = null; // { key, name } para desfazer
  $: hiddenApps = apps.filter((a) => isHidden(a, $prefs.hidden));
  $: accessoryApps = apps.filter((a) => a.accessory && !isHidden(a, $prefs.hidden));
  $: listed = apps.filter((a) => {
    const searching = query.trim().length > 0;
    if (isHidden(a, $prefs.hidden) && !showHidden && !searching) return false;
    if (a.accessory && !showAccessories && !searching) return false;
    return true;
  });
  function hideApp(app) {
    toggleHidden(app.key);
    lastHidden = { key: app.key, name: app.name };
  }
  // [C20] Ocultar/Mostrar pelo menu ... do card, com o mesmo desfazer do [C16].
  function toggleFromMenu(app) {
    if (isHidden(app, $prefs.hidden)) toggleHidden(app.key);
    else hideApp(app);
  }
  function undoHide() {
    if (lastHidden) toggleHidden(lastHidden.key);
    lastHidden = null;
  }
  let organizing = false;
  // Início: segurar um app por 2 s entra no modo de organizar (e mostra a lixeira); o botão direito abre um menu.
  const HOLD_MS = 2000;
  let holdTimer = null;
  let heldJustNow = false;
  let appMenu = null; // { app, x, y } ou null
  function holdStart(event) {
    if (!forceCompact || event.button !== 0 || organizing) return;
    if (event.target.closest('input, textarea, select, [contenteditable]')) return;
    clearTimeout(holdTimer);
    holdTimer = setTimeout(() => {
      organizing = true;
      heldJustNow = true;
      holdTimer = null;
      navigator.vibrate?.(15);
    }, HOLD_MS);
  }
  function holdEnd() {
    clearTimeout(holdTimer);
    holdTimer = null;
  }
  // Depois de segurar, o toque que solta não deve abrir o app.
  function swallowAfterHold(event) {
    if (!heldJustNow) return;
    heldJustNow = false;
    event.preventDefault();
    event.stopPropagation();
  }
  function openAppMenu(event, app) {
    if (!forceCompact) return;
    event.preventDefault();
    appMenu = { app, x: event.clientX, y: event.clientY };
  }
  function hideFromHome(app) {
    appMenu = null;
    hideApp(app);
  }
  let dragKey = null;
  let dragGroup = null;
  let newName = '';
  let creatingGroup = false;
  let groupInput;
  function openCreateGroup() {
    creatingGroup = true;
    organizing = true;
    requestAnimationFrame(() => groupInput?.focus());
  }
  let renamingId = null;
  let renameText = '';

  onMount(loadLayout);

  $: compact = forceCompact;
  // [C22] Layout de Apps/Início deste aparelho: modo, tamanho, campos e agrupamento.
  $: layout = forceCompact ? { ...resolveAppsLayout($prefs), mode: 'compacto' } : resolveAppsLayout($prefs);
  $: view = layout.mode;
  const LAYOUT_ICONS = { atrio: Grid2x2, cards: LayoutGrid, lista: List, compacto: Rows3 };
  const setLayout = (patch) => prefs.update((p) => withAppsLayout(p, patch));
  $: collapsed = new Set($prefs.collapsedGroups ?? []);
  // Recolher vale só fora de Organizar; em Organizar o grupo sempre aparece aberto, para receber arrasto.
  // Busca/filtro ativo reabre tudo: resultado nunca fica escondido atrás do recolhido.
  const isFolded = (s) => !organizing && !query.trim() && state === 'todos' && collapsed.has(s.id ?? 'sem-grupo');
  $: count = (id) => filterApps(listed, '', id).length;
  // Filtro que ficou vazio some da tela: volta para todos em vez de prender a lista vazia.
  $: if (state !== 'todos' && !count(state)) state = 'todos';
  $: allowed = new Set(filterApps(listed, query, state).map((a) => a.key));
  $: groupedSections = sectionsFor(listed, $homeLayout).map((s) => ({ ...s, shown: s.apps.filter((a) => allowed.has(a.key)) }));
  // [C22] Tudo junto numa seção só; em Organizar os grupos voltam, para mover entre eles.
  $: baseSections = organizing || layout.grouped ? groupedSections : flattenSections(groupedSections);
  // Pin: Fixados no topo fora de Organizar (em Organizar, grupos normais p/ arrastar).
  $: sections = organizing ? baseSections : withPinnedSection(baseSections, $prefs.pinnedApps ?? [], $t('grid.pinned'));
  // Fora de Organizar, grupo sem app visível some; em Organizar, aparece para receber arrasto.
  $: visible = organizing ? sections : sections.filter((s) => s.shown.length);

  const keysOf = (s) => s.shown.map((a) => a.key);
  const place = (key, groupId, beforeKey) => key && changeLayout(placeApp($homeLayout, key, groupId, beforeKey));
  const newId = () => Math.random().toString(36).slice(2, 10).padEnd(6, '0');

  function createGroup() {
    const name = newName.trim();
    if (!name) return;
    changeLayout(addGroup($homeLayout, name, newId()));
    newName = '';
    creatingGroup = false;
  }

  function startRename(s) {
    renamingId = s.id;
    renameText = s.name;
  }

  function finishRename(s) {
    if (renamingId !== s.id) return;
    const name = renameText.trim();
    if (name && name !== s.name) changeLayout(renameGroup($homeLayout, s.id, name));
    renamingId = null;
  }

  function dropOnCard(s, targetKey) {
    place(dragKey, s.id, targetKey);
    dragKey = null;
  }

  function dropOnSection(s) {
    if (dragGroup) return;
    place(dragKey, s.id, null);
    dragKey = null;
  }

  function dropOnHeader(s) {
    if (dragGroup) {
      if (s.id && dragGroup !== s.id) changeLayout(moveGroup($homeLayout, dragGroup, s.id));
      dragGroup = null;
    } else {
      place(dragKey, s.id, null);
      dragKey = null;
    }
  }

  const groupIndex = (id) => $homeLayout.groups.findIndex((g) => g.id === id);
</script>

<div class="tools">
  <input class="vl-input" type="search" placeholder={$t('grid.filter')} aria-label={$t('grid.filter')} bind:value={query} />
  <div class="chips" role="group" aria-label={$t('grid.status')}>
    {#each FILTERS as [id, label]}
      {#if id === 'todos' || count(id)}
        <button type="button" class="chip" class:active={state === id} aria-pressed={state === id} on:click={() => (state = id)}>{label} <span>{count(id)}</span></button>
      {/if}
    {/each}
  </div>
  {#if !forceCompact && accessoryApps.length}
    <button type="button" class="chip" class:active={showAccessories} aria-pressed={showAccessories} on:click={() => (showAccessories = !showAccessories)}>{$t('grid.accessories')} <span>{accessoryApps.length}</span></button>
  {/if}
  {#if !forceCompact && hiddenApps.length}
    <button type="button" class="chip" class:active={showHidden} aria-pressed={showHidden} on:click={() => (showHidden = !showHidden)}>{$t('grid.hiddenApps')} <span>{hiddenApps.length}</span></button>
  {/if}
  <button type="button" class="vl-btn vl-btn-sm" aria-pressed={organizing} on:click={() => (organizing = !organizing)}><GripVertical size={14} /> {organizing ? $t('common.done') : $t('grid.organize')}</button>
  <button type="button" class="vl-btn vl-btn-sm" on:click={openCreateGroup}><FolderPlus size={14} /> {$t('grid.createGroup')}</button>
  {#if $me.data?.role === 'admin'}<button type="button" class="vl-btn vl-btn-sm" on:click={() => shortcutForm.set(true)}><Link2 size={14} /> {$t('grid.newShortcut')}</button>{/if}
  {#if !forceCompact}
    <div class="view-toggle" role="group" aria-label={$t('grid.view')}>
      {#each APPS_LAYOUTS as mode (mode)}
        <button type="button" class:active={view === mode} aria-pressed={view === mode} on:click={() => setLayout({ mode })}>
          <svelte:component this={LAYOUT_ICONS[mode]} size={14} /> {$t(`grid.layout.${mode}`)}
        </button>
      {/each}
    </div>
    <details class="layout-options">
      <summary><SlidersHorizontal size={14} /> {$t('grid.layoutOptions')}</summary>
      <div class="layout-panel vl-overlay">
        <span class="layout-label">{$t('grid.layoutSize')}</span>
        <div class="view-toggle" role="group" aria-label={$t('grid.layoutSize')}>
          {#each APPS_SIZES as size (size)}
            <button type="button" class:active={layout.size === size} aria-pressed={layout.size === size} on:click={() => setLayout({ size })}>{$t(`grid.size.${size}`)}</button>
          {/each}
        </div>
        <label><input type="checkbox" checked={layout.showDomain} on:change={(e) => setLayout({ showDomain: e.currentTarget.checked })} /> {$t('grid.showDomain')}</label>
        <label><input type="checkbox" checked={layout.showState} on:change={(e) => setLayout({ showState: e.currentTarget.checked })} /> {$t('grid.showState')}</label>
        <label><input type="checkbox" checked={layout.showDescription} on:change={(e) => setLayout({ showDescription: e.currentTarget.checked })} /> {$t('grid.showDescription')}</label>
        <label><input type="checkbox" checked={layout.grouped} on:change={(e) => setLayout({ grouped: e.currentTarget.checked })} /> {$t('grid.grouped')}</label>
        <p>{$t('grid.layoutDeviceHelp')}</p>
      </div>
    </details>
  {/if}
</div>

{#if lastHidden}
  <p class="undo-bar" role="status"><strong>{lastHidden.name}</strong> {$t('grid.hiddenMsg')}
    <button type="button" class="vl-btn vl-btn-sm" on:click={undoHide}>{$t('grid.undo')}</button>
    <button type="button" class="vl-btn vl-btn-sm" on:click={() => (lastHidden = null)}>OK</button>
  </p>
{/if}
{#if organizing || creatingGroup}
  <div class="group-tools">
    <form class="new-group" on:submit|preventDefault={createGroup}>
      <input class="vl-input" type="text" maxlength="40" bind:this={groupInput} placeholder={$t('grid.groupName')} aria-label={$t('grid.newGroupName')} bind:value={newName} />
      <button type="submit" class="vl-btn vl-btn-sm" disabled={!newName.trim()}><FolderPlus size={14} /> {$t('grid.createGroup')}</button>
    </form>
    <p>{$t('grid.dragHelp')}</p>
  </div>
{/if}
{#if $layoutError}<p class="error" role="alert">{$layoutError}</p>{/if}

<div class="sections">
  {#each visible as s (s.id ?? 'sem-grupo')}
    <section class="section" class:dragging={dragGroup !== null && dragGroup === s.id} aria-label={s.name ?? $t('grid.noGroup')}
      on:dragover|preventDefault on:drop|preventDefault={() => dropOnSection(s)}>
        {#if organizing || layout.grouped || s.name}
        <div class="section-head" role="group" aria-label={s.name ?? $t('grid.noGroup')} draggable={organizing && !!s.id}
          on:dragstart={() => (dragGroup = s.id)} on:dragend={() => (dragGroup = null)}
          on:dragover|preventDefault on:drop|stopPropagation|preventDefault={() => dropOnHeader(s)}>
          {#if !organizing}
            <button type="button" class="fold" aria-expanded={!isFolded(s)} aria-label={`${isFolded(s) ? $t('grid.expand') : $t('grid.collapse')} grupo ${s.name ?? $t('grid.noGroup')}`} on:click={() => toggleCollapsed(s.id ?? 'sem-grupo')}>
              {#if isFolded(s)}<ChevronRight size={16} />{:else}<ChevronDown size={16} />{/if}
            </button>
          {/if}
          {#if renamingId === s.id}
            <input class="vl-input rename" type="text" maxlength="40" aria-label={`Novo nome do grupo ${s.name}`}
              bind:value={renameText} on:blur={() => finishRename(s)}
              on:keydown={(e) => { if (e.key === 'Enter') e.currentTarget.blur(); if (e.key === 'Escape') renamingId = null; }} />
          {:else}
            <h3>{s.name ?? $t('grid.noGroup')} <span class="group-count">{s.shown.length}</span></h3>
          {/if}
          {#if organizing && s.id}
            <div class="group-actions">
              <button type="button" class="vl-icon-btn" aria-label={`Renomear grupo ${s.name}`} on:click={() => startRename(s)}><Pencil size={16} /></button>
              <button type="button" class="vl-icon-btn" aria-label={`Subir grupo ${s.name}`} disabled={groupIndex(s.id) === 0} on:click={() => changeLayout(nudgeGroup($homeLayout, s.id, -1))}><ArrowUp size={16} /></button>
              <button type="button" class="vl-icon-btn" aria-label={`Descer grupo ${s.name}`} disabled={groupIndex(s.id) === $homeLayout.groups.length - 1} on:click={() => changeLayout(nudgeGroup($homeLayout, s.id, 1))}><ArrowDown size={16} /></button>
              <button type="button" class="vl-icon-btn" aria-label={`Apagar grupo ${s.name}`} on:click={() => changeLayout(removeGroup($homeLayout, s.id))}><Trash2 size={16} /></button>
            </div>
          {/if}
        </div>
        {/if}

      {#if s.shown.length && !isFolded(s)}
        <div class="grid mode-{view} size-{layout.size}" class:compact class:organizing>
          {#each s.shown as app, i (app.key)}
            {#if organizing}
              <div class="slot" class:dragging={dragKey === app.key} draggable="true" role="group" aria-label={`Card de ${app.name}`}
                on:dragstart={() => (dragKey = app.key)} on:dragend={() => (dragKey = null)}
                on:dragover|preventDefault on:drop|stopPropagation|preventDefault={() => dropOnCard(s, app.key)}>
                <AppCard {app} {compact} variant={variantForMode(view)} size={layout.size}
                  showDomain={layout.showDomain} showState={layout.showState} showDescription={layout.showDescription} />
                <button type="button" class="hide-app" aria-label={$t('av.apps.removeFromHome').replace('{name}', app.name)} title={$t('av.apps.removeFromHomeTitle')} on:click={() => toggleHidden(app.key)}><Trash2 size={14} /></button>
                <div class="move">
                  <select class="vl-input" aria-label={`Grupo de ${app.name}`} value={groupOf($homeLayout, app.key) ?? ''}
                    on:change={(e) => changeLayout(placeApp($homeLayout, app.key, e.currentTarget.value || null, null))}>
                    <option value="">{$t('grid.noGroup')}</option>
                    {#each $homeLayout.groups as g (g.id)}<option value={g.id}>{g.name}</option>{/each}
                  </select>
                  <button type="button" class="vl-icon-btn" aria-label={`Subir ${app.name}`} disabled={i === 0} on:click={() => changeLayout(nudgeInSection($homeLayout, app.key, -1, keysOf(s), s.id))}><ArrowUp size={16} /></button>
                  <button type="button" class="vl-icon-btn" aria-label={`Descer ${app.name}`} disabled={i === s.shown.length - 1} on:click={() => changeLayout(nudgeInSection($homeLayout, app.key, 1, keysOf(s), s.id))}><ArrowDown size={16} /></button>
                </div>
              </div>
            {:else}
              <div class="card-wrap">
                <div class="hold" role="presentation" on:pointerdown={holdStart} on:pointerup={holdEnd} on:pointerleave={holdEnd}
                  on:pointermove={(e) => e.buttons === 0 && holdEnd()} on:click|capture={swallowAfterHold} on:contextmenu={(e) => openAppMenu(e, app)}>
                  <AppCard {app} {compact} variant={variantForMode(view)} size={layout.size}
                    showDomain={layout.showDomain} showState={layout.showState} showDescription={layout.showDescription}
                    hidden={isHidden(app, $prefs.hidden)} onToggleHidden={() => toggleFromMenu(app)}
                    pinned={isPinned($prefs.pinnedApps ?? [], app.key)} onTogglePin={() => togglePinnedApp(app.key)}
                    groups={$homeLayout.groups} currentGroup={groupOf($homeLayout, app.key)}
                    onMoveToGroup={(gid) => changeLayout(placeApp($homeLayout, app.key, gid, null))}
                    onCreateGroup={openCreateGroup} />
                </div>
              </div>
            {/if}
          {/each}
        </div>
      {:else if organizing && s.id}
        <p class="empty-group">{$t('grid.dropHere')}</p>
      {/if}
    </section>
  {:else}
    <p>{$t('grid.noMatch')}</p>
  {/each}
</div>

{#if appMenu}
  <div class="app-menu vl-overlay" role="menu" style="left: {Math.min(appMenu.x, window.innerWidth - 220)}px; top: {Math.min(appMenu.y, window.innerHeight - 140)}px">
    <button type="button" role="menuitem" on:click={() => { openAppPanel(appMenu.app); appMenu = null; }}>Ver no painel do app</button>
    <button type="button" role="menuitem" class="danger" on:click={() => hideFromHome(appMenu.app)}><Trash2 size={14} /> {$t('widgets.removeHome')}</button>
  </div>
{/if}
<svelte:window on:keydown={(e) => e.key === 'Escape' && (appMenu = null)} on:click={(e) => { if (appMenu && !e.target.closest('.app-menu')) appMenu = null; }} />

<style>
  .tools { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
  .tools .vl-input { width: 220px; }
  .chips { display: flex; gap: 6px; flex-wrap: wrap; flex: 1; }
  .chip { padding: 6px 11px; border: 1px solid var(--vl-border); border-radius: 999px; background: var(--vl-surface); color: var(--vl-text-muted); font: inherit; font-size: 13px; cursor: pointer; }
  .chip span { font-variant-numeric: tabular-nums; }
  .chip.active { background: linear-gradient(var(--vl-accent-soft), var(--vl-accent-soft)), var(--vl-surface); color: var(--vl-accent-text); border-color: transparent; font-weight: 600; }
  .group-tools { display: flex; flex-direction: column; gap: 6px; }
  .new-group { display: flex; gap: 8px; flex-wrap: wrap; }
  .new-group .vl-input { width: 240px; }
  .sections { display: flex; flex-direction: column; gap: 18px; }
  .section { display: flex; flex-direction: column; gap: 10px; min-width: 0; border-radius: 10px; }
  .section.dragging { opacity: 0.6; }
  .section-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
  .group-count { font-weight: 500; color: var(--vl-text-dim); font-variant-numeric: tabular-nums; }
  .section-head h3 { margin: 0; font-size: 14px; font-weight: 600; color: var(--vl-text-muted); }
  .section-head .rename { flex: 1; max-width: 280px; }
  .section-head .fold { display: inline-flex; align-items: center; padding: 0; border: 0; background: none; color: var(--vl-text-muted); cursor: pointer; }
  .section-head .fold:hover { color: var(--vl-text); }
  :global(.mobile-shell) .section-head .fold { min-width: 44px; min-height: 44px; justify-content: center; }
  .section-head[draggable="true"] { cursor: grab; }
  .group-actions, .move { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
  .move .vl-input { flex: 1 1 150px; min-width: 150px; width: auto; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(260px, 100%), 1fr)); gap: 14px; }
  .grid.compact { grid-template-columns: repeat(auto-fill, minmax(min(190px, 100%), 1fr)); gap: 8px; }
  /* Cards estilo Átrio: duas colunas no celular, mais no desktop, sem apertar. */
  .grid.mode-cards { grid-template-columns: repeat(auto-fill, minmax(min(168px, 100%), 1fr)); gap: 12px; }
  .grid.mode-atrio { grid-template-columns: repeat(auto-fill, minmax(min(150px, 100%), 1fr)); gap: 12px; }
  .grid.mode-lista { grid-template-columns: 1fr; gap: 8px; }
  .grid.mode-compacto { grid-template-columns: repeat(auto-fill, minmax(min(220px, 100%), 1fr)); gap: 6px; }
  .grid.mode-cards.size-pequeno { grid-template-columns: repeat(auto-fill, minmax(min(132px, 100%), 1fr)); }
  .grid.mode-cards.size-grande { grid-template-columns: repeat(auto-fill, minmax(min(210px, 100%), 1fr)); }
  .grid.mode-atrio.size-pequeno { grid-template-columns: repeat(auto-fill, minmax(min(116px, 100%), 1fr)); }
  .grid.mode-atrio.size-grande { grid-template-columns: repeat(auto-fill, minmax(min(190px, 100%), 1fr)); }
  .grid.mode-compacto.size-pequeno { grid-template-columns: repeat(auto-fill, minmax(min(180px, 100%), 1fr)); }
  .grid.mode-compacto.size-grande { grid-template-columns: repeat(auto-fill, minmax(min(280px, 100%), 1fr)); }
  .layout-options { position: relative; }
  .layout-options summary { display: inline-flex; align-items: center; gap: 6px; min-height: 36px; padding: 6px 12px; border: 1px solid var(--vl-border); border-radius: 10px; background: var(--vl-surface); color: var(--vl-text-muted); font-size: 13px; cursor: pointer; list-style: none; }
  .layout-panel { position: absolute; right: 0; top: calc(100% + 6px); z-index: 60; display: flex; flex-direction: column; gap: 10px; min-width: 240px; padding: 14px; border-radius: 10px; }
  .layout-panel label { display: flex; align-items: center; gap: 9px; min-height: 32px; font-size: 13px; cursor: pointer; }
  .layout-panel input[type="checkbox"] { width: 18px; height: 18px; flex: none; }
  .layout-label { font-size: 12px; font-weight: 600; color: var(--vl-text-muted); }
  .layout-panel p { font-size: 12px; }
  /* Organizar precisa de largura para o campo Grupo não cortar o texto: uma coluna no celular. */
  .grid.organizing { grid-template-columns: repeat(auto-fill, minmax(min(300px, 100%), 1fr)); }
  .view-toggle { display: inline-flex; border: 1px solid var(--vl-border); border-radius: 10px; overflow: hidden; }
  .view-toggle button { display: inline-flex; align-items: center; gap: 6px; min-height: 36px; padding: 6px 12px; border: 0; background: var(--vl-surface); color: var(--vl-text-muted); font: inherit; font-size: 13px; cursor: pointer; }
  .view-toggle button.active { background: linear-gradient(var(--vl-accent-soft), var(--vl-accent-soft)), var(--vl-surface); color: var(--vl-accent-text); font-weight: 600; }
  .hold { display: contents; }
  .card-wrap { position: relative; min-width: 0; }
  .undo-bar { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; padding: 10px 14px; border: 1px solid var(--vl-border); border-radius: 10px; background: var(--vl-surface); font-size: 13px; }
  .hide-app { position: absolute; top: 6px; right: 6px; z-index: 2; display: grid; place-items: center; min-width: 30px; min-height: 30px; border-radius: 9px; border: 1px solid var(--vl-border-strong); background: var(--vl-surface-solid); color: var(--vl-text); cursor: pointer; }
  .hide-app:hover { color: var(--vl-red); }
  .app-menu { position: fixed; z-index: 50; display: flex; flex-direction: column; min-width: 200px; padding: 6px; border-radius: 10px; }
  .app-menu button { display: flex; align-items: center; gap: 8px; padding: 9px 10px; border: 0; border-radius: 8px; background: none; color: var(--vl-text); font: inherit; font-size: 13px; text-align: left; cursor: pointer; }
  .app-menu button:hover, .app-menu button:focus-visible { background: var(--vl-surface-hover); }
  .app-menu button.danger { color: var(--vl-red); }
  .slot { position: relative; display: flex; flex-direction: column; gap: 6px; min-width: 0; cursor: grab; border-radius: 10px; }
  .slot.dragging { opacity: 0.5; }
  p { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  .error { color: var(--vl-red); }
  .empty-group { padding: 14px; border: 1px dashed var(--vl-border-strong); border-radius: 10px; text-align: center; }
  /* No celular e na prévia do celular, onde a largura da janela não serve de medida. */
  :global(.mobile-shell) .tools .vl-input { flex: 1 1 100%; width: auto; min-width: 0; }
  :global(.mobile-shell) .chips { order: 1; flex: 1 1 100%; }
  :global(.mobile-shell) .chip { min-height: 38px; }
  :global(.mobile-shell) .view-toggle button { min-height: 44px; }
  :global(.mobile-shell) .layout-options summary { min-height: 44px; }
  :global(.mobile-shell) .layout-panel label { min-height: 44px; }
  :global(.mobile-shell) .vl-icon-btn, :global(.mobile-shell) .move .vl-input { min-height: 44px; }
  :global(.mobile-shell) .vl-icon-btn { min-width: 44px; }
</style>
