<script>
  // Monitores de uma página pública de status do Uptime Kuma. O servidor lê a página e guarda por 60 segundos.
  import { onDestroy } from 'svelte';
  import { api } from '../../lib/api.js';
  import { t, locale } from '../../lib/i18n.js';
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

  const LABEL = { up: 'hm.w.kuma.up', down: 'hm.w.kuma.down', pending: 'hm.w.kuma.pending', maintenance: 'hm.w.kuma.maintenance', unknown: 'hm.w.kuma.unknown' };
  const COLOR = { up: 'vl-dot-green', down: 'vl-dot-red' };
</script>

<section class="widget vl-glass" aria-label={$t('hm.w.kuma.aria').replace('{title}', widget.title)}>
  <header><strong>{data?.title || widget.title}</strong></header>
  {#if data}
    <ul>
      {#each data.monitors as m (m.name)}
        <li>
          <span class="vl-dot {COLOR[m.status] ?? ''}"></span>
          <span class="name">{m.name}</span>
          <small>{LABEL[m.status] ? $t(LABEL[m.status]) : m.status}{m.uptime != null ? $t('hm.w.kuma.uptime').replace('{percent}', Number(m.uptime).toLocaleString($locale)) : ''}</small>
        </li>
      {:else}
        <li class="muted">{$t('hm.w.kuma.none')}</li>
      {/each}
    </ul>
  {:else if error}
    <p role="alert">{error}</p>
    <button type="button" class="vl-btn vl-btn-sm" on:click={load}>{$t('common.retry')}</button>
  {:else}
    <Loading inline text={$t('hm.w.kuma.loading')} />
  {/if}
</section>

<style>
  .widget { display: flex; flex-direction: column; gap: 10px; min-width: 0; padding: 16px; border-radius: 10px; }
  header { font-size: 14px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  ul { display: grid; gap: 8px; margin: 0; padding: 0; list-style: none; }
  li { display: flex; align-items: center; gap: 8px; min-width: 0; font-size: 13px; }
  .name { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  small { flex: none; margin-left: auto; font-size: 12px; color: var(--vl-text-muted); font-variant-numeric: tabular-nums; }
  .muted, p { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  .widget > .vl-btn { align-self: flex-start; }
</style>
