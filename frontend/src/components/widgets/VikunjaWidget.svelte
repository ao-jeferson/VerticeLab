<script>
  // Tarefas abertas de um projeto do Vikunja. O servidor lê com o token salvo e guarda por 5 minutos.
  import { onDestroy } from 'svelte';
  import { api } from '../../lib/api.js';
  import { t, locale } from '../../lib/i18n.js';
  import Loading from '../Loading.svelte';
  export let widget;

  const EVERY = 5 * 60 * 1000;
  let data = null;
  let error = '';
  let turn = 0;

  async function load() {
    const mine = ++turn;
    try {
      const fresh = await api(`/api/widgets/${widget.id}/vikunja`);
      if (mine === turn) { data = fresh; error = ''; }
    } catch (e) {
      if (mine === turn) error = e.message;
    }
  }

  load();
  const timer = setInterval(load, EVERY);
  onDestroy(() => { turn++; clearInterval(timer); });

  $: day = (iso) => new Date(`${iso.slice(0, 10)}T12:00:00`).toLocaleDateString($locale);
</script>

<section class="widget vl-glass" aria-label={$t('hm.w.vikunja.aria').replace('{title}', widget.title)}>
  <header><strong>{widget.title}</strong></header>
  {#if data}
    <ul>
      {#each data.tasks as task}
        <li>
          <a href={task.link} target="_blank" rel="noreferrer noopener">{task.title}</a>
          {#if task.due}<small>{day(task.due)}</small>{/if}
        </li>
      {:else}
        <li class="muted">{$t('hm.w.vikunja.none')}</li>
      {/each}
    </ul>
  {:else if error}
    <p role="alert">{error}</p>
    <button type="button" class="vl-btn vl-btn-sm" on:click={load}>{$t('common.retry')}</button>
  {:else}
    <Loading inline text={$t('hm.w.vikunja.loading')} />
  {/if}
</section>

<style>
  .widget { display: flex; flex-direction: column; gap: 10px; min-width: 0; padding: 16px; border-radius: 10px; }
  header { font-size: 14px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  ul { display: grid; gap: 8px; margin: 0; padding: 0; list-style: none; }
  li { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; min-width: 0; font-size: 13px; }
  a { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: inherit; }
  a:hover { text-decoration: underline; }
  small { flex: none; font-size: 12px; color: var(--vl-text-muted); }
  .muted, p { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  .widget > .vl-btn { align-self: flex-start; }
</style>
