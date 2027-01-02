<script>
  // Cotação de venda e compra do dólar, do euro e da libra, pela PTAX do Banco Central (dado público, sem chave).
  import { onDestroy } from 'svelte';
  import { api } from '../../lib/api.js';
  import { t, locale, DICT } from '../../lib/i18n.js';
  import Loading from '../Loading.svelte';
  export let widget;

  const EVERY = 60 * 60 * 1000;
  const NAMES = { USD: 'hm.w.rates.usd', EUR: 'hm.w.rates.eur', GBP: 'hm.w.rates.gbp' };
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

  $: money = (n) => Number(n).toLocaleString($locale, { style: 'currency', currency: 'BRL' });
  $: title = !widget.title || widget.title === DICT['pt-BR']['hm.wd.ratesTitle'] ? $t('hm.wd.ratesTitle') : widget.title;
  $: rateDate = data?.rates[0]?.data ? new Date(`${data.rates[0].data}T12:00:00`).toLocaleDateString($locale) : '';
</script>

<section class="widget vl-glass" aria-label={$t('hm.w.rates.aria').replace('{title}', title)}>
  <header><strong>{title}</strong></header>
  {#if data}
    <table>
      <thead><tr><th>{$t('hm.w.rates.currency')}</th><th>{$t('hm.w.rates.buy')}</th><th>{$t('hm.w.rates.sell')}</th></tr></thead>
      <tbody>
        {#each data.rates as r (r.moeda)}
          <tr><td>{NAMES[r.moeda] ? $t(NAMES[r.moeda]) : r.moeda}</td><td>{money(r.compra)}</td><td>{money(r.venda)}</td></tr>
        {/each}
      </tbody>
    </table>
    <small>{$t('hm.w.rates.dateSource').replace('{date}', rateDate)}</small>
  {:else if error}
    <p role="alert">{error}</p>
    <button type="button" class="vl-btn vl-btn-sm" on:click={load}>{$t('common.retry')}</button>
  {:else}
    <Loading inline text={$t('hm.w.rates.loading')} />
  {/if}
</section>

<style>
  .widget { display: flex; flex-direction: column; gap: 10px; min-width: 0; padding: 16px; border-radius: 10px; }
  header { font-size: 14px; }
  table { width: 100%; border-collapse: collapse; font-size: 13px; font-variant-numeric: tabular-nums; }
  th, td { padding: 4px 6px; text-align: left; }
  th { font-weight: 600; color: var(--vl-text-muted); }
  td:nth-child(n+2), th:nth-child(n+2) { text-align: right; }
  small { font-size: 12px; color: var(--vl-text-muted); }
  .muted, p { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  .widget > .vl-btn { align-self: flex-start; }
</style>
