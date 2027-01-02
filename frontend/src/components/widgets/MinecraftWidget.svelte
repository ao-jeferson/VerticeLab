<script>
  // Estado de um servidor Minecraft: online, jogadores e versão. O servidor consulta e guarda por 60 segundos.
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
      const fresh = await api(`/api/widgets/${widget.id}/minecraft`);
      if (mine === turn) { data = fresh; error = ''; }
    } catch (e) {
      if (mine === turn) error = e.message;
    }
  }

  load();
  const timer = setInterval(load, EVERY);
  onDestroy(() => { turn++; clearInterval(timer); });
</script>

<section class="widget vl-glass" aria-label={$t('hm.w.minecraft.aria').replace('{title}', widget.title)}>
  <header>
    <strong>{widget.title}</strong>
    {#if data}<span class="vl-dot {data.online ? 'vl-dot-green' : 'vl-dot-red'}"></span>{/if}
  </header>
  {#if data}
    <div class="row"><b>{data.online ? $t('hm.w.status.online') : 'Offline'}</b>{#if data.online}<span>{$t('hm.w.minecraft.players').replace('{players}', Number(data.players).toLocaleString($locale)).replace('{max}', Number(data.max).toLocaleString($locale))}</span>{/if}</div>
    {#if data.online && data.version}<small>{$t('hm.w.minecraft.version').replace('{version}', data.version)}</small>{/if}
    {#if data.online && data.motd}<p>{data.motd}</p>{/if}
  {:else if error}
    <p role="alert">{error}</p>
    <button type="button" class="vl-btn vl-btn-sm" on:click={load}>{$t('common.retry')}</button>
  {:else}
    <Loading inline text={$t('hm.w.minecraft.loading')} />
  {/if}
</section>

<style>
  .widget { display: flex; flex-direction: column; gap: 8px; min-width: 0; padding: 16px; border-radius: 10px; }
  header { display: flex; align-items: center; gap: 8px; min-width: 0; font-size: 14px; }
  header strong { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .row { display: flex; align-items: baseline; gap: 10px; font-size: 14px; }
  .row span { font-variant-numeric: tabular-nums; color: var(--vl-text-muted); }
  small { font-size: 12px; color: var(--vl-text-muted); }
  p { margin: 0; font-size: 13px; color: var(--vl-text-muted); overflow-wrap: anywhere; }
  .widget > .vl-btn { align-self: flex-start; }
</style>
