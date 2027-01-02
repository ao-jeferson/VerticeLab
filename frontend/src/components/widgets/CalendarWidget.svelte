<script>
  // Próximos eventos de um calendário .ics. O servidor lê o arquivo e guarda por 15 minutos.
  import { onDestroy } from 'svelte';
  import { api } from '../../lib/api.js';
  import { t, locale } from '../../lib/i18n.js';
  import Loading from '../Loading.svelte';
  export let widget;

  const EVERY = 15 * 60 * 1000;
  let data = null;
  let error = '';
  let turn = 0;

  async function load() {
    const mine = ++turn;
    try {
      const fresh = await api(`/api/widgets/${widget.id}/calendar`);
      if (mine === turn) { data = fresh; error = ''; }
    } catch (e) {
      if (mine === turn) error = e.message;
    }
  }

  load();
  const timer = setInterval(load, EVERY);
  onDestroy(() => { turn++; clearInterval(timer); });

  $: when = (event) => {
    const at = new Date(event.at * 1000);
    return event.all_day
      ? at.toLocaleDateString($locale, { weekday: 'short', day: '2-digit', month: '2-digit', timeZone: 'UTC' })
      : at.toLocaleString($locale, { weekday: 'short', day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
  };
</script>

<section class="widget vl-glass" aria-label={$t('hm.w.calendar.aria').replace('{title}', widget.title)}>
  <header><strong>{data?.title || widget.title}</strong></header>
  {#if data}
    <ol>
      {#each data.events as event}
        <li><span class="name">{event.title}</span><small>{when(event)}</small></li>
      {:else}
        <li class="muted">{$t('hm.w.calendar.none')}</li>
      {/each}
    </ol>
  {:else if error}
    <p role="alert">{error}</p>
    <button type="button" class="vl-btn vl-btn-sm" on:click={load}>{$t('common.retry')}</button>
  {:else}
    <Loading inline text={$t('hm.w.calendar.loading')} />
  {/if}
</section>

<style>
  .widget { display: flex; flex-direction: column; gap: 10px; min-width: 0; padding: 16px; border-radius: 10px; }
  header { font-size: 14px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  ol { display: grid; gap: 8px; margin: 0; padding: 0; list-style: none; }
  li { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; min-width: 0; font-size: 13px; }
  .name { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  small { flex: none; font-size: 12px; color: var(--vl-text-muted); font-variant-numeric: tabular-nums; }
  .muted, p { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  .widget > .vl-btn { align-self: flex-start; }
</style>
