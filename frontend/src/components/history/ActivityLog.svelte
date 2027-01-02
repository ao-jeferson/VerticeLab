<script>
  // Tudo que o painel fez, do mais novo para o mais antigo, em páginas.
  import { onDestroy } from 'svelte';
  import { t, locale } from '../../lib/i18n.js';
  import { ListTree } from 'lucide-svelte';
  import { api } from '../../lib/api.js';
  import { formatWhen } from '../../lib/versions.js';
  import { pageSize } from '../../lib/page-size.js';
  import Loading from '../Loading.svelte';
  import PageSize from '../PageSize.svelte';
  import Collapsible from '../Collapsible.svelte';
  import { countBadge, searchForcesOpen } from '../../lib/collapse.js';

  let size = pageSize('atividades', 20);
  let items = [];
  let search = '';
  let more = false;
  let loading = false;
  let error = '';
  let turn = 0;
  let timer;
  onDestroy(() => { turn = -1; clearTimeout(timer); });

  async function load(next = false) {
    if (turn < 0) return;
    const mine = ++turn;
    loading = true;
    try {
      const before = next && items.length ? `&before=${items[items.length - 1].id}` : '';
      const { activity } = await api(`/api/activity?limit=${size}${before}&search=${encodeURIComponent(search.trim())}`);
      if (mine !== turn) return;
      items = next ? [...items, ...activity] : activity;
      more = size > 0 && activity.length === size;
      error = '';
    } catch (e) {
      if (mine === turn) error = $t('hi.activityError').replace('{error}', e.message);
    } finally {
      if (mine === turn) loading = false;
    }
  }
  load();

  function onSearch() {
    clearTimeout(timer);
    timer = setTimeout(() => load(), 300);
  }
</script>

<section class="card vl-glass">
  <Collapsible id="historico-atividades" title={$t('hi.activities')} badge={countBadge(items.length)} hint={$t('hi.activitiesHint')} forceOpen={searchForcesOpen(search)}>
    <ListTree size={16} slot="icon" />
    <svelte:fragment slot="actions">
      <input class="vl-input" type="search" placeholder={$t('hi.searchActivity')} aria-label={$t('hi.searchInActivities')} bind:value={search} on:input={onSearch} />
      <PageSize list="atividades" bind:value={size} onChange={() => load()} />
    </svelte:fragment>

  {#if error}<p class="error" role="alert">{error}</p>{/if}
  <ul>
    {#each items as a (a.id)}
      <li><span class="action">{a.action}</span><span class="detail">{a.detail}</span><time datetime={a.time}>{formatWhen(a.time, undefined, false, $locale)}</time></li>
    {/each}
  </ul>
  {#if loading && !items.length}<Loading text={$t('hi.readingActivities')} />
  {:else if !items.length && !error}<p>{search.trim() ? $t('hi.noSearchResults') : $t('hi.noActivity')}</p>{/if}
  {#if more}<button type="button" class="vl-btn vl-btn-sm" disabled={loading} on:click={() => load(true)}>{$t('hi.showOlderF')}</button>{/if}
  </Collapsible>
</section>

<style>
  .card { display: flex; flex-direction: column; gap: 14px; padding: 16px; border-radius: var(--vl-radius-lg); }
  .head { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 12px; }
  .head .vl-input { flex: 0 1 280px; }
  h2 { display: flex; align-items: center; gap: 8px; margin: 0; font-size: 15px; }
  p { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  .error { color: var(--vl-red); }
  ul { list-style: none; margin: 0; padding: 0; }
  li { display: flex; align-items: baseline; flex-wrap: wrap; gap: 4px 10px; padding: 9px 0; font-size: 13px; }
  li + li { border-top: 1px solid var(--vl-border); }
  .action { min-width: 92px; font-size: 12px; color: var(--vl-text-muted); }
  .detail { flex: 1 1 200px; min-width: 0; overflow-wrap: anywhere; }
  time { font-size: 12px; color: var(--vl-text-muted); white-space: nowrap; }
  .vl-btn { align-self: center; }
</style>
