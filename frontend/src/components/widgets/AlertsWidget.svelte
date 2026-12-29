<script>
  // Últimos alertas do servidor, do histórico que também alimenta os avisos (inclusive o ntfy).
  import { onDestroy } from 'svelte';
  import { api } from '../../lib/api.js';
  import Loading from '../Loading.svelte';
  export let widget;

  const EVERY = 60 * 1000;
  let alerts = null;
  let error = '';
  let turn = 0;

  async function load() {
    const mine = ++turn;
    try {
      const fresh = await api('/api/alerts/history?limit=5');
      if (mine === turn) { alerts = fresh.alerts; error = ''; }
    } catch (e) {
      if (mine === turn) error = e.message;
    }
  }

  load();
  const timer = setInterval(load, EVERY);
  onDestroy(() => { turn++; clearInterval(timer); });

  const when = (iso) => new Date(iso).toLocaleString('pt-BR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
</script>

<section class="widget vl-glass" aria-label={`Alertas ${widget.title}`}>
  <header><strong>{widget.title}</strong></header>
  {#if alerts}
    <ul>
      {#each alerts as a (a.id)}
        <li>
          <span class="text">{a.text}</span>
          <small>{when(a.started)}{a.notified ? ' · avisado' : ''}{a.ended ? '' : ' · aberto'}</small>
        </li>
      {:else}
        <li class="muted">Nenhum alerta recente.</li>
      {/each}
    </ul>
  {:else if error}
    <p role="alert">{error}</p>
    <button type="button" class="vl-btn vl-btn-sm" on:click={load}>Tentar de novo</button>
  {:else}
    <Loading inline text="Lendo os alertas…" />
  {/if}
</section>

<style>
  .widget { display: flex; flex-direction: column; gap: 10px; min-width: 0; padding: 16px; border-radius: 14px; }
  header { font-size: 14px; }
  ul { display: grid; gap: 8px; margin: 0; padding: 0; list-style: none; }
  li { display: flex; flex-direction: column; gap: 2px; min-width: 0; font-size: 13px; }
  .text { overflow-wrap: anywhere; }
  small { font-size: 12px; color: var(--vl-text-muted); }
  .muted, p { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  .widget > .vl-btn { align-self: flex-start; }
</style>
