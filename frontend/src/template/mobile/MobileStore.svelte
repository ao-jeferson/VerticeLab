<script>
  // Loja do celular v3: catálogo cedo, busca, filtros em chips e grade
  // compacta (lista alternável salva). Instalar abre o fluxo real da Loja.
  import { onDestroy, onMount } from 'svelte';
  import { ArrowLeft, ChevronRight, LayoutGrid, List, Search, SlidersHorizontal, Star } from 'lucide-svelte';
  import { api } from '../../lib/api.js';
  import { catalogQuery } from '../../lib/store-install.js';
  import { readFavorites, toggleFavorite, writeFavorites } from '../../lib/favorites.js';
  import { prefs } from '../../lib/prefs.js';
  import { resolveMobileView, withMobileView } from '../../lib/mobile-v3.js';
  import { storeApp } from '../store.js';
  import { t } from '../../lib/i18n.js';
  import SelfhIcon from '../components/SelfhIcon.svelte';
  import Loading from '../../components/Loading.svelte';
  import StoreView from '../views/StoreView.svelte';
  import { activeRoute, gitopsApp } from '../store.js';

  let q = '';
  let category = '';
  let sort = '';
  let page = 1;
  let list = null;
  let error = '';
  let loading = false;
  let detail = false;
  let favoriteIds = readFavorites();
  let onlyFavorites = false;
  let timer;
  let request = 0;
  const SIZE = 24;

  async function load(nextPage = 1, append = false) {
    const id = ++request;
    page = nextPage;
    loading = true;
    try {
      const data = await api(catalogQuery({ q, category, sort, page, size: SIZE }));
      if (id !== request) return;
      list = append && list ? { ...data, apps: [...(list.apps ?? []), ...(data.apps ?? [])] } : data;
      error = '';
    } catch (e) {
      if (id === request) error = e.message;
    } finally {
      if (id === request) loading = false;
    }
  }
  function onSearch() {
    clearTimeout(timer);
    timer = setTimeout(() => load(1), 150);
  }
  function pick(cat) {
    category = cat;
    onlyFavorites = false;
    load(1);
  }
  function cycleSort() {
    sort = sort === '' ? 'az' : sort === 'az' ? 'za' : '';
    load(1);
  }
  function togglePin(id) {
    favoriteIds = toggleFavorite(favoriteIds, id);
    writeFavorites(favoriteIds);
  }
  function open(item) {
    storeApp.set(item);
    detail = true;
    window.scrollTo(0, 0);
  }
  function openApps(name) {
    gitopsApp.set(name);
    activeRoute.set('gitops');
  }

  onMount(() => load(1));
  onDestroy(() => clearTimeout(timer));

  $: categories = Object.entries(list?.counts ?? {}).filter(([name]) => name);
  $: total = list?.total ?? list?.apps?.length ?? null;
  $: shown = (list?.apps ?? []).filter((a) => !onlyFavorites || favoriteIds.includes(a.id));
  $: view = resolveMobileView($prefs, 'mobileStoreView');
  $: sortLabel = sort === 'az' ? `${$t('mobile.sortName')} A–Z` : sort === 'za' ? `${$t('mobile.sortName')} Z–A` : $t('mobile.featured');
  const setView = (next) => prefs.update((p) => withMobileView(p, 'mobileStoreView', next));
</script>

{#if detail}
  <button type="button" class="back" on:click={() => { detail = false; load(page); }}>
    <ArrowLeft size={16} /> {$t('mobile.backCatalog')}
  </button>
  <StoreView onOpenApps={openApps} />
{:else}
  <div class="mv-title-row">
    <div>
      <h1>{$t('nav.store')}</h1>
      <div class="mv-sub">{total != null ? `${total} ${$t(total === 1 ? 'mobile.storeAppOne' : 'mobile.storeApps')} · ` : ''}{$t('mobile.publishGit')}</div>
    </div>
    <button type="button" class="mv-action" aria-pressed={onlyFavorites} aria-label={$t('mobile.favoritesOnly')} on:click={() => { onlyFavorites = !onlyFavorites; }}>
      <Star size={15} fill={onlyFavorites ? 'currentColor' : 'none'} /> {favoriteIds.length}
    </button>
  </div>

  <div class="mv-search">
    <label class="mv-searchbox">
      <Search size={17} />
      <input type="search" placeholder={$t('mobile.searchStore')} aria-label={$t('mobile.searchStore')} bind:value={q} on:input={onSearch} />
    </label>
    <button type="button" class="mv-filterbtn" on:click={cycleSort}>
      <SlidersHorizontal size={15} /> {$t('mobile.filters')}{sort ? ' · 1' : ''}
    </button>
    <button type="button" class="mv-filterbtn icon-only" aria-label={view === 'grade' ? $t('mobile.list') : $t('mobile.grid')} aria-pressed={view === 'grade'} on:click={() => setView(view === 'grade' ? 'lista' : 'grade')}>
      {#if view === 'grade'}<List size={16} />{:else}<LayoutGrid size={16} />{/if}
    </button>
  </div>

  <div class="mv-chips" role="group" aria-label={$t('mobile.filters')}>
    <button type="button" class="mv-chip" class:sel={!category && !onlyFavorites} on:click={() => pick('')}>{$t('mobile.featured')}</button>
    {#each categories as [name, count]}
      <button type="button" class="mv-chip" class:sel={category === name} on:click={() => pick(name)}>{name} {count}</button>
    {/each}
  </div>

  <div class="mv-sec"><span>{category || $t('mobile.featuredSection')}</span><span class="sort-label">{sortLabel}</span></div>

  {#if error}
    <p class="mv-empty" role="alert">{$t('mobile.catalogUnavailable')}: {error}</p>
    <button type="button" class="mv-action" on:click={() => load(1)}>{$t('common.retry')}</button>
  {:else if loading && !list}
    <Loading text={$t('mobile.loadingApps')} />
  {:else if !shown.length}
    <p class="mv-empty">{$t('mobile.noStoreApps')}</p>
  {:else if view === 'grade'}
    <div class="grid">
      {#each shown as item (item.id)}
        <article class="card">
          <button type="button" class="card-main" on:click={() => open(item)}>
            <span class="mv-tile big"><SelfhIcon slug={item.id} url={item.icon} alt="" size={28} name={item.name} /></span>
            <span class="mv-name">{item.name}</span>
            <span class="mv-domain">{item.category || item.id}</span>
          </button>
          <div class="card-actions">
            {#if item.installed}
              <span class="installed">{$t('mobile.installedLabel')}</span>
            {:else}
              <button type="button" class="install" on:click={() => open(item)}>{$t('mobile.install')}</button>
            {/if}
            <button type="button" class="pin" aria-label={`${$t('mobile.favorites')} ${item.name}`} aria-pressed={favoriteIds.includes(item.id)} on:click={() => togglePin(item.id)}>
              <Star size={16} fill={favoriteIds.includes(item.id) ? 'currentColor' : 'none'} />
            </button>
          </div>
        </article>
      {/each}
    </div>
  {:else}
    <div class="mv-listcard">
      {#each shown as item (item.id)}
        <div class="row-wrap">
          <button type="button" class="mv-row main-row" on:click={() => open(item)}>
            <span class="mv-tile"><SelfhIcon slug={item.id} url={item.icon} alt="" size={21} name={item.name} /></span>
            <span class="mv-grow">
              <span class="mv-name">{item.name}</span>
              <span class="mv-domain">{item.category || item.id}</span>
              {#if item.description}<span class="mv-desc">{item.description}</span>{/if}
            </span>
            {#if item.installed}<span class="installed">{$t('mobile.installedLabel')}</span>{:else}<span class="install-label">{$t('mobile.install')}</span>{/if}
            <ChevronRight size={16} />
          </button>
          <button type="button" class="pin" aria-label={`${$t('mobile.favorites')} ${item.name}`} aria-pressed={favoriteIds.includes(item.id)} on:click={() => togglePin(item.id)}>
            <Star size={16} fill={favoriteIds.includes(item.id) ? 'currentColor' : 'none'} />
          </button>
        </div>
      {/each}
    </div>
  {/if}

  {#if list && (list.apps?.length ?? 0) < (list.total ?? 0) && !onlyFavorites}
    <button type="button" class="more" disabled={loading} on:click={() => load(page + 1, true)}>
      {loading ? $t('mobile.loadingApps') : $t('mobile.loadMore')}
    </button>
  {/if}
{/if}

<style>
  .back { display: inline-flex; align-items: center; gap: 6px; min-height: 44px; margin: 4px 0 10px; padding: 0 4px; border: 0; background: none; color: #6ea8fe; font: inherit; font-size: 13.5px; font-weight: 600; cursor: pointer; }
  .icon-only { padding: 10px; }
  .sort-label { letter-spacing: 0; text-transform: none; font-weight: 500; }
  .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
  .card { background: #11161f; border: 1px solid #1e2635; border-radius: 10px; padding: 12px; display: flex; flex-direction: column; gap: 10px; min-width: 0; }
  .card-main { display: flex; flex-direction: column; align-items: flex-start; gap: 6px; min-height: 96px; padding: 0; border: 0; background: none; color: inherit; font: inherit; text-align: left; cursor: pointer; min-width: 0; width: 100%; }
  .mv-tile.big { width: 52px; height: 52px; border-radius: 10px; }
  .mv-domain { display: block; max-width: 100%; }
  .mv-desc {
    display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
    font-size: 12px; color: #8b96a9; line-height: 1.35;
  }
  .card-actions { display: flex; align-items: center; gap: 8px; margin-top: auto; }
  .install { min-height: 40px; background: #d93a42; color: #fff; border: 0; font: inherit; font-size: 12.5px; font-weight: 700; padding: 8px 15px; border-radius: 10px; cursor: pointer; }
  .install-label { background: #d93a42; color: #fff; font-size: 12.5px; font-weight: 700; padding: 8px 15px; border-radius: 10px; flex: none; }
  .installed { font-size: 11.5px; font-weight: 700; color: #4ade80; background: rgba(53,199,89,.12); padding: 8px 11px; border-radius: 10px; flex: none; }
  .pin { width: 44px; height: 44px; margin-left: auto; border: 0; background: none; color: #8b96a9; display: grid; place-items: center; cursor: pointer; flex: none; }
  .pin[aria-pressed='true'] { color: #fbbf24; }
  .row-wrap { display: flex; align-items: stretch; border-bottom: 1px solid #1a212f; }
  .row-wrap:last-child { border-bottom: 0; }
  .main-row { flex: 1; min-width: 0; border-bottom: 0; }
  .more { width: 100%; min-height: 48px; margin-top: 14px; border: 1px solid #283144; border-radius: 10px; background: #11161f; color: inherit; font: inherit; font-size: 13.5px; font-weight: 600; cursor: pointer; }
</style>
