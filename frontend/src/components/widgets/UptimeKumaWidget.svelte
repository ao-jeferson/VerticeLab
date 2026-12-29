<script>
  // Monitores de uma página pública de status do Uptime Kuma. O servidor lê a página e guarda por 60 segundos.
  import { onDestroy } from 'svelte';
  import { api } from '../../lib/api.js';
  import Loading from '../Loading.svelte';
  export let widget;

  const EVERY = 60 * 1000;
  let data = null;
  let error = '';
  let turn = 0;

  async function load() {
    const mine = ++turn;
    try {
      const fresh = await api(`/api/widgets/${widget.id}/uptime-kuma`);
      if (mine === turn) { data = fresh; error = ''; }
    } catch (e) {
      if (mine === turn) error = e.message;
    }
  }

  load();
  const timer = setInterval(load, EVERY);
  onDestroy(() => { turn++; clearInterval(timer); });

  const LABEL = { up: 'No ar', down: 'Fora do ar', pending: 'Verificando', maintenance: 'Manutenção', unknown: 'Sem dados' };
  const COLOR = { up: 'vl-dot-green', down: 'vl-dot-red' };
</script>

<section class="widget vl-glass" aria-label={`Status ${widget.title}`}>
  <header><strong>{data?.title || widget.title}</strong></header>
  {#if data}
    <ul>
      {#each data.monitors as m (m.name)}
        <li>
          <span class="vl-dot {COLOR[m.status] ?? ''}"></span>
          <span class="name">{m.name}</span>
          <small>{LABEL[m.status]}{m.uptime != null ? ` · ${m.uptime}% em 24 h` : ''}</small>
        </li>
      {:else}
        <li class="muted">Nenhum monitor na página.</li>
      {/each}
    </ul>
  {:else if error}
    <p role="alert">{error}</p>
    <button type="button" class="vl-btn vl-btn-sm" on:click={load}>Tentar de novo</button>
  {:else}
    <Loading inline text="Lendo a página de status…" />
  {/if}
</section>

<style>
  .widget { display: flex; flex-direction: column; gap: 10px; min-width: 0; padding: 16px; border-radius: 14px; }
  header { font-size: 14px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  ul { display: grid; gap: 8px; margin: 0; padding: 0; list-style: none; }
  li { display: flex; align-items: center; gap: 8px; min-width: 0; font-size: 13px; }
  .name { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  small { flex: none; margin-left: auto; font-size: 12px; color: var(--vl-text-muted); font-variant-numeric: tabular-nums; }
  .muted, p { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  .widget > .vl-btn { align-self: flex-start; }
</style>
