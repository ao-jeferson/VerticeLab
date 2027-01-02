<script>
  // Últimos alertas do servidor, do histórico que também alimenta os avisos (inclusive o ntfy).
  import { onDestroy } from 'svelte';
  import { api } from '../../lib/api.js';
  import { groupAlerts } from '../../lib/alerts.js';
  import { t, locale, DICT } from '../../lib/i18n.js';
  import Loading from '../Loading.svelte';
  export let widget;

  const EVERY = 60 * 1000;
  let alerts = null;
  let error = '';
  let turn = 0;

  async function load() {
    const mine = ++turn;
    try {
      const fresh = await api('/api/alerts/history?limit=30');
      if (mine === turn) { alerts = groupAlerts(fresh.alerts).slice(0, 5); error = ''; }
    } catch (e) {
      if (mine === turn) error = e.message;
    }
  }

  load();
  const timer = setInterval(load, EVERY);
  onDestroy(() => { turn++; clearInterval(timer); });

  $: when = (iso) => new Date(iso).toLocaleString($locale, { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
  $: title = !widget.title || widget.title === DICT['pt-BR']['hm.wd.kind.alerts'] ? $t('hm.wd.kind.alerts') : widget.title;
</script>

<section class="widget vl-glass" aria-label={$t('hm.w.alerts.aria').replace('{title}', title)}>
  <header><strong>{title}</strong></header>
  {#if alerts}
    <ul>
      {#each alerts as a (a.subject)}
        <li>
          <span class="text">{a.text}{#if a.count > 1} <span class="count">×{a.count.toLocaleString($locale)}</span>{/if}</span>
          <small>{when(a.latest)}{a.count > 1 ? $t('hm.w.alerts.latestOf').replace('{count}', a.count.toLocaleString($locale)) : ''}{a.notified ? $t('hm.w.alerts.notified') : ''}{a.open ? $t('hm.w.alerts.open') : ''}</small>
        </li>
      {:else}
        <li class="muted">{$t('hm.w.alerts.none')}</li>
      {/each}
    </ul>
  {:else if error}
    <p role="alert">{error}</p>
    <button type="button" class="vl-btn vl-btn-sm" on:click={load}>{$t('common.retry')}</button>
  {:else}
    <Loading inline text={$t('hm.w.alerts.loading')} />
  {/if}
</section>

<style>
  .widget { display: flex; flex-direction: column; gap: 10px; min-width: 0; padding: 16px; border-radius: 10px; }
  header { font-size: 14px; }
  ul { display: grid; gap: 8px; margin: 0; padding: 0; list-style: none; }
  li { display: flex; flex-direction: column; gap: 2px; min-width: 0; font-size: 13px; }
  .text { overflow-wrap: break-word; }
  .count { font-weight: 700; color: var(--vl-amber); }
  small { font-size: 12px; color: var(--vl-text-muted); }
  .muted, p { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  .widget > .vl-btn { align-self: flex-start; }
</style>
