<script>
  // Última versão publicada de um repositório. O servidor consulta o GitHub e guarda por 15 minutos.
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
      const fresh = await api(`/api/widgets/${widget.id}/github`);
      if (mine === turn) { data = fresh; error = ''; }
    } catch (e) {
      if (mine === turn) error = e.message;
    }
  }

  $: if (widget.id) { data = null; load(); }
  const timer = setInterval(load, EVERY);
  onDestroy(() => { turn++; clearInterval(timer); });
</script>

<section class="widget vl-glass" aria-label={widget.title}>
  <div class="name">{widget.title}</div>
  {#if error}
    <p class="error" role="alert">{error}</p>
  {:else if !data}
    <Loading />
  {:else}
    <a class="big" href={data.url} target="_blank" rel="noreferrer">{data.tag}</a>
    <small class="muted">
      {data.name !== data.tag ? `${data.name} · ` : ''}{data.published_at ? new Date(data.published_at).toLocaleDateString($locale) : ''}
      {data.prerelease ? $t('hm.w.github.prerelease') : ''}
    </small>
  {/if}
</section>

<style>
  .widget { display: flex; flex-direction: column; gap: 4px; min-width: 0; padding: 16px; border-radius: 10px; }
  .name { font-size: 15px; font-weight: 600; overflow-wrap: anywhere; }
  .big { font-size: 24px; font-weight: 600; color: inherit; overflow-wrap: anywhere; }
  .muted { font-size: 13px; color: var(--vl-text-muted); }
  .error { font-size: 13px; color: var(--vl-danger, #c0392b); margin: 0; }
</style>
