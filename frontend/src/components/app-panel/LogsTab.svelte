<script>
  // Últimas linhas do log de um container, com filtro. Ao vivo, acompanha o fim, a menos que a pessoa role para cima.
  import { afterUpdate, beforeUpdate, onDestroy } from 'svelte';
  import { api } from '../../lib/api.js';
  import { stripAnsi } from '../../lib/format.js';
  import Loading from '../Loading.svelte';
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
    lines = null; error = ''; stick = true;
    read(target);
  }
  $: choose(name);

  function toggleLive() {
    live = !live;
    if (live) read(name); else clearTimeout(timer);
  }

  $: q = query.trim().toLowerCase();
  $: shown = lines && (q ? lines.filter((l) => l.toLowerCase().includes(q)) : lines);

  beforeUpdate(() => { if (box) stick = box.scrollHeight - box.scrollTop - box.clientHeight < 40; });
  afterUpdate(() => { if (box && stick) box.scrollTop = box.scrollHeight; });
</script>

<div class="logs">
  <div class="tools">
    {#if app.containers.length > 1}
      <select class="vl-select" aria-label="Container" bind:value={name}>
        {#each app.containers as c}<option value={c.name}>{c.name}</option>{/each}
      </select>
    {/if}
    <input class="vl-input" type="search" placeholder="Filtrar linhas" aria-label="Filtrar linhas" bind:value={query} />
    <button type="button" class="vl-btn vl-btn-sm" aria-pressed={live} on:click={toggleLive}><span class="vl-dot {live ? 'vl-dot-green' : 'vl-dot-amber'}"></span> {live ? 'Ao vivo' : 'Pausado'}</button>
  </div>
  {#if error}<p role="alert">Não foi possível ler o log: {error}</p>{/if}
  {#if shown}
    <!-- svelte-ignore a11y-no-noninteractive-tabindex -->
    <pre bind:this={box} tabindex="0" aria-label={`Log de ${name}`}>{shown.join('\n') || (q ? 'Nenhuma linha com este texto nas últimas 500.' : 'Este container ainda não escreveu nada no log.')}</pre>
  {:else if !error}
    <Loading text="Lendo o log…" />
  {/if}
</div>

<style>
  .logs { display: flex; flex-direction: column; gap: 10px; height: 100%; }
  .tools { display: flex; gap: 8px; flex-wrap: wrap; }
  .tools .vl-select, .tools .vl-input { flex: 1 1 140px; width: auto; min-width: 0; }
  pre { flex: 1; min-height: 160px; margin: 0; padding: 12px; overflow: auto; border: 1px solid var(--vl-border); border-radius: 12px; background: var(--vl-inset); font: 12px/1.55 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; white-space: pre-wrap; overflow-wrap: anywhere; }
  p { margin: 0; font-size: 13px; color: var(--vl-red); }
</style>
