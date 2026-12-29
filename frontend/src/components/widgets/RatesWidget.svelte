<script>
  // Cotação de venda e compra do dólar, do euro e da libra, pela PTAX do Banco Central (dado público, sem chave).
  import { onDestroy } from 'svelte';
  import { api } from '../../lib/api.js';
  import Loading from '../Loading.svelte';
  export let widget;

  const EVERY = 60 * 60 * 1000;
  const NAMES = { USD: 'Dólar', EUR: 'Euro', GBP: 'Libra' };
  let data = null;
  let error = '';
  let turn = 0;

  async function load() {
    const mine = ++turn;
    try {
      const fresh = await api(`/api/widgets/${widget.id}/rates`);
      if (mine === turn) { data = fresh; error = ''; }
    } catch (e) {
      if (mine === turn) error = e.message;
    }
  }

  load();
  const timer = setInterval(load, EVERY);
  onDestroy(() => { turn++; clearInterval(timer); });

  const money = (n) => Number(n).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
</script>

<section class="widget vl-glass" aria-label={`Cotações ${widget.title}`}>
  <header><strong>{widget.title}</strong></header>
  {#if data}
    <table>
      <thead><tr><th>Moeda</th><th>Compra</th><th>Venda</th></tr></thead>
      <tbody>
        {#each data.rates as r (r.moeda)}
          <tr><td>{NAMES[r.moeda] ?? r.moeda}</td><td>{money(r.compra)}</td><td>{money(r.venda)}</td></tr>
        {/each}
      </tbody>
    </table>
    <small>Data da cotação: {data.rates[0]?.data.split('-').reverse().join('/')} · Fonte: PTAX, Banco Central do Brasil</small>
  {:else if error}
    <p role="alert">{error}</p>
    <button type="button" class="vl-btn vl-btn-sm" on:click={load}>Tentar de novo</button>
  {:else}
    <Loading inline text="Lendo as cotações…" />
  {/if}
</section>

<style>
  .widget { display: flex; flex-direction: column; gap: 10px; min-width: 0; padding: 16px; border-radius: 14px; }
  header { font-size: 14px; }
  table { width: 100%; border-collapse: collapse; font-size: 13px; font-variant-numeric: tabular-nums; }
  th, td { padding: 4px 6px; text-align: left; }
  th { font-weight: 600; color: var(--vl-text-muted); }
  td:nth-child(n+2), th:nth-child(n+2) { text-align: right; }
  small { font-size: 12px; color: var(--vl-text-muted); }
  .muted, p { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  .widget > .vl-btn { align-self: flex-start; }
</style>
