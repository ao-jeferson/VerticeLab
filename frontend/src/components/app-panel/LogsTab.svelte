<script>
  // Últimas linhas do log de um container, com filtro. Ao vivo, acompanha o fim, a menos que a pessoa role para cima.
  // O log também pode abrir num modal centralizado, que pode ser expandido na horizontal.
  import { afterUpdate, beforeUpdate, onDestroy } from 'svelte';
  import { Eraser, Maximize2, Minimize2, RotateCcw, X } from 'lucide-svelte';
  import { api } from '../../lib/api.js';
  import { stripAnsi } from '../../lib/format.js';
  import { linesAfterClear } from '../../lib/log-view.js';
  import Loading from '../Loading.svelte';
  import AiExplain from '../AiExplain.svelte';
  import LogCopyButtons from './LogCopyButtons.svelte';
  import { t } from '../../lib/i18n.js';
  export let app;
  // Container a mostrar de início (atalho da Operação); sem ele, o principal do app.
  export let container = '';

  let name = app.main.name;
  function pick(c) {
    if (c && app.containers.some((x) => x.name === c)) name = c;
  }
  $: pick(container);
  let lines = null;
  let error = '';
  let query = '';
  let live = true;
  let box;
  let stick = true;
  let timer;
  let turn = 0;
  let modal = false;
  // Retrato das linhas ao limpar a apresentação [C5]; null = sem limpeza.
  let cleared = null;
  let wide = false;
  onDestroy(() => { turn = -1; clearTimeout(timer); });

  async function read(target) {
    clearTimeout(timer);
    const mine = ++turn;
    try {
      const r = await api(`/api/containers/${encodeURIComponent(target)}/logs?tail=500`);
      if (mine !== turn) return;
      lines = stripAnsi(r.logs).split('\n').filter(Boolean);
      error = '';
    } catch (e) {
      if (mine !== turn) return;
      error = e.message;
    }
    if (live) timer = setTimeout(() => read(target), 3000);
  }

  function choose(target) {
    lines = null; error = ''; stick = true; cleared = null;
    read(target);
  }
  $: choose(name);

  function toggleLive() {
    live = !live;
    if (live) read(name); else clearTimeout(timer);
  }

  // Limpar só esconde o que está apresentado; o log do container fica intacto
  // e as linhas novas continuam entrando. Recarregar mostra o completo de novo.
  function clearShown() { cleared = lines ? [...lines] : []; stick = true; }
  function reloadFull() { cleared = null; stick = true; read(name); }

  $: q = query.trim().toLowerCase();
  $: visible = lines && linesAfterClear(lines, cleared);
  $: shown = visible && (q ? visible.filter((l) => l.toLowerCase().includes(q)) : visible);
  $: emptyText = $t(q ? 'ap.logs.emptyFilter' : cleared ? 'ap.logs.emptyCleared' : 'ap.logs.emptyNone');

  function onKey(e) {
    if (modal && e.key === 'Escape') modal = false;
  }

  beforeUpdate(() => { if (box) stick = box.scrollHeight - box.scrollTop - box.clientHeight < 40; });
  afterUpdate(() => { if (box && stick) box.scrollTop = box.scrollHeight; });
</script>

<svelte:window on:keydown={onKey} />

<div class="logs">
  <div class="tools">
    {#if app.containers.length > 1}
      <select class="vl-select" aria-label={$t('ap.common.container')} bind:value={name}>
        {#each app.containers as c}<option value={c.name}>{c.name}</option>{/each}
      </select>
    {/if}
    <input class="vl-input" type="search" placeholder={$t('ap.logs.filter')} aria-label={$t('ap.logs.filter')} bind:value={query} />
    <button type="button" class="vl-btn vl-btn-sm" aria-pressed={live} on:click={toggleLive}><span class="vl-dot {live ? 'vl-dot-green' : 'vl-dot-amber'}"></span> {live ? $t('ap.logs.live') : $t('ap.logs.paused')}</button>
    <button type="button" class="vl-btn vl-btn-sm" on:click={clearShown} disabled={!lines?.length}><Eraser size={14} /> {$t('ap.logs.clear')}</button>
    {#if cleared}<button type="button" class="vl-btn vl-btn-sm" on:click={reloadFull}><RotateCcw size={14} /> {$t('ap.logs.reloadFull')}</button>{/if}
    <button type="button" class="vl-btn vl-btn-sm" on:click={() => { modal = true; wide = false; }}><Maximize2 size={14} /> {$t('ap.logs.openWindow')}</button>
  </div>
  <LogCopyButtons {name} {query} visibleText={shown ? shown.join('\n') : ''} />
  {#if error}<p role="alert">{$t('ap.logs.readError').replace('{error}', error)}</p>{/if}
  {#if shown && shown.length}<AiExplain text={`${$t('ap.logs.explainText').replace('{name}', name)}\n${shown.slice(-120).join('\n')}`} label={$t('ap.logs.explain')} />{/if}
  {#if modal}
    <div class="inline-note">{$t('ap.logs.inWindow')}</div>
  {:else if shown}
    <!-- svelte-ignore a11y-no-noninteractive-tabindex -->
    <pre bind:this={box} tabindex="0" aria-label={$t('ap.logs.logOf').replace('{name}', name)}>{shown.join('\n') || emptyText}</pre>
  {:else if !error}
    <Loading text={$t('ap.logs.reading')} />
  {/if}
</div>

{#if modal}
  <div class="backdrop" on:click|self={() => (modal = false)} role="presentation">
    <div class="dialog" class:wide role="dialog" aria-modal="true" aria-labelledby="log-dialog-title">
      <header>
        <h3 id="log-dialog-title">{$t('ap.logs.logOf').replace('{name}', name)}</h3>
        <div class="head-actions">
          <button type="button" class="vl-btn vl-btn-sm" aria-pressed={wide} on:click={() => (wide = !wide)}>
            {#if wide}<Minimize2 size={14} /> {$t('ap.logs.collapse')}{:else}<Maximize2 size={14} /> {$t('ap.logs.expand')}{/if}
          </button>
          <button type="button" class="vl-icon-btn" aria-label={$t('ap.panel.close')} on:click={() => (modal = false)}><X size={18} /></button>
        </div>
      </header>
      <div class="tools">
        {#if app.containers.length > 1}
          <select class="vl-select" aria-label={$t('ap.common.container')} bind:value={name}>
            {#each app.containers as c}<option value={c.name}>{c.name}</option>{/each}
          </select>
        {/if}
        <input class="vl-input" type="search" placeholder={$t('ap.logs.filter')} aria-label={$t('ap.logs.filter')} bind:value={query} />
        <button type="button" class="vl-btn vl-btn-sm" aria-pressed={live} on:click={toggleLive}><span class="vl-dot {live ? 'vl-dot-green' : 'vl-dot-amber'}"></span> {live ? $t('ap.logs.live') : $t('ap.logs.paused')}</button>
        <button type="button" class="vl-btn vl-btn-sm" on:click={clearShown} disabled={!lines?.length}><Eraser size={14} /> {$t('ap.logs.clear')}</button>
        {#if cleared}<button type="button" class="vl-btn vl-btn-sm" on:click={reloadFull}><RotateCcw size={14} /> {$t('ap.logs.reloadFull')}</button>{/if}
      </div>
      <LogCopyButtons {name} {query} visibleText={shown ? shown.join('\n') : ''} />
      {#if error}<p role="alert">{$t('ap.logs.readError').replace('{error}', error)}</p>{/if}
      {#if shown}
        <pre bind:this={box} tabindex="0" aria-label={$t('ap.logs.logOf').replace('{name}', name)}>{shown.join('\n') || emptyText}</pre>
      {:else if !error}
        <Loading text={$t('ap.logs.reading')} />
      {/if}
    </div>
  </div>
{/if}

<style>
  .logs { display: flex; flex-direction: column; gap: 10px; height: 100%; }
  .tools { display: flex; gap: 8px; flex-wrap: wrap; }
  .tools .vl-select, .tools .vl-input { flex: 1 1 140px; width: auto; min-width: 0; }
  pre { flex: 1; min-height: 160px; margin: 0; padding: 12px; overflow: auto; border: 1px solid var(--vl-border); border-radius: 10px; background: var(--vl-inset); font: 12px/1.55 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; white-space: pre-wrap; overflow-wrap: anywhere; user-select: text; -webkit-user-select: text; cursor: text; }
  p { margin: 0; font-size: 13px; color: var(--vl-red); }
  .inline-note { padding: 24px 12px; font-size: 13px; color: var(--vl-text-muted); text-align: center; border: 1px dashed var(--vl-border); border-radius: 10px; }

  .backdrop { position: fixed; inset: 0; z-index: 60; display: grid; place-items: center; padding: 16px; background: rgba(0, 0, 0, 0.6); }
  .dialog { width: min(860px, 100%); height: min(78vh, 760px); display: flex; flex-direction: column; gap: 12px; padding: 18px; border-radius: var(--vl-radius-lg); border: 1px solid var(--vl-border-strong); background: var(--vl-surface-solid); color: var(--vl-text); box-shadow: var(--vl-shadow); transition: width 0.2s ease; }
  .dialog.wide { width: min(1600px, 100%); }
  .dialog pre { flex: 1; min-height: 0; }
  header { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; }
  h3 { margin: 0; font-size: 16px; }
  .head-actions { display: flex; align-items: center; gap: 6px; }
</style>
