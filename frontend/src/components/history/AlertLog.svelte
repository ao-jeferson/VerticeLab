<script>
  // Alertas que passaram da espera: quando começaram, quanto duraram e se foram enviados.
  import { onDestroy } from 'svelte';
  import { BellRing } from 'lucide-svelte';
  import { api } from '../../lib/api.js';
  import { duration } from '../../lib/alerts.js';
  import { formatWhen } from '../../lib/versions.js';
  import Loading from '../Loading.svelte';

  const PAGE = 15;
  let items = [];
  let more = false;
  let loading = false;
  let error = '';
  let alive = true;
  onDestroy(() => { alive = false; });

  async function load() {
    loading = true;
    try {
      const before = items.length ? `&before=${items[items.length - 1].id}` : '';
      const { alerts } = await api(`/api/alerts/history?limit=${PAGE}${before}`);
      if (!alive) return;
      items = [...items, ...alerts];
      more = alerts.length === PAGE;
      error = '';
    } catch (e) {
      error = `Não foi possível ler os alertas: ${e.message}`;
    } finally {
      loading = false;
    }
  }
  load();
</script>

<section class="card vl-glass">
  <div>
    <h2><BellRing size={16} /> Alertas</h2>
    <p>Ficam guardados por 90 dias. Um app que cai e volta conta como um alerta só.</p>
  </div>
  {#if error}<p class="error" role="alert">{error}</p>{/if}
  <ul>
    {#each items as a (a.id)}
      <li>
        <span class="vl-badge" class:vl-badge-red={!a.ended}>{a.ended ? 'Resolvido' : 'Aberto'}</span>
        <span class="detail">{a.text}</span>
        <small>{formatWhen(a.started)}{a.ended ? ` · durou ${duration(a.started, a.ended)}` : ''}{a.notified ? ' · avisado' : ''}</small>
      </li>
    {/each}
  </ul>
  {#if loading && !items.length}<Loading text="Lendo os alertas…" />
  {:else if !items.length && !error}<p>Nenhum alerta registrado.</p>{/if}
  {#if more}<button type="button" class="vl-btn vl-btn-sm" disabled={loading} on:click={load}>Mostrar mais antigos</button>{/if}
</section>

<style>
  .card { display: flex; flex-direction: column; gap: 14px; padding: 16px; border-radius: var(--vl-radius-lg); }
  h2 { display: flex; align-items: center; gap: 8px; margin: 0; font-size: 15px; }
  p { margin: 0; font-size: 12.5px; color: var(--vl-text-muted); }
  .error { color: var(--vl-red); }
  ul { list-style: none; margin: 0; padding: 0; }
  li { display: flex; align-items: center; flex-wrap: wrap; gap: 4px 10px; padding: 9px 0; font-size: 13px; }
  li + li { border-top: 1px solid var(--vl-border); }
  .vl-badge { flex: none; }
  .detail { flex: 1 1 200px; min-width: 0; overflow-wrap: anywhere; }
  small { font-size: 12px; color: var(--vl-text-muted); }
  .vl-btn { align-self: center; }
</style>
