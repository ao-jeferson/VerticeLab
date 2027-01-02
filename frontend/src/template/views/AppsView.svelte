<script>
  // Apps no computador ([C13]): a mesma grade completa do celular — cards estilo
  // Átrio com ícone, estado e domínio, busca, filtros, Cards/Lista e Organizar.
  // Antes esta tela só existia no celular; no computador, "Apps" caía na lista
  // pobre do GitOps e a Loja ficava escondida no menu do avatar.
  import { t } from '../../lib/i18n.js';
  import { Boxes, GitBranch, LayoutGrid, ShoppingBag } from 'lucide-svelte';
  import { activeRoute, themeState } from '../store.js';
  import { containers, installedApps, isAdmin } from '../../lib/live.js';
  import { appCount } from '../../lib/redesenho-nav.js';
  import AppGrid from '../../components/AppGrid.svelte';
  import Loading from '../../components/Loading.svelte';

  // A grade filtra acessórios [C15] e escondidos [C16], com chips para revelar.
  $: apps = $installedApps.data ?? [];
  $: redesenho = $themeState.shell === 'redesenho';
  // Uma lista, uma contagem: a mesma derivacao do badge da lateral.
  $: count = appCount(apps);
  $: containerCount = $containers.data?.containers?.length ?? null;
</script>

<section class="page">
  <div class="page-header">
    <div>
      <h1>Apps</h1>
      <p>{count ? $t('av.apps.count').replace('{count}', count) : ''}</p>
    </div>
    <div class="header-actions">
      {#if $isAdmin}
        <button type="button" class="vl-btn" on:click={() => activeRoute.set('loja')}><ShoppingBag size={14} /> {$t('nav.store')}</button>
      {/if}
      {#if redesenho}
        <span class="view-toggle" role="group" aria-label={$t('nav.gitops')}>
          <button type="button" class="vl-btn" aria-pressed="true"><LayoutGrid size={14} /> {$t('nav.installed')}{count ? ` · ${count}` : ''}</button>
          <button type="button" class="vl-btn" aria-pressed="false" on:click={() => activeRoute.set('gitops')}><Boxes size={14} /> {$t('nav.containers')}{containerCount ? ` · ${containerCount}` : ''}</button>
        </span>
      {:else}
        <button type="button" class="vl-btn" on:click={() => activeRoute.set('gitops')}><GitBranch size={14} /> {$t('nav.versionsGit')}</button>
      {/if}
    </div>
  </div>
  {#if apps.length}
    <AppGrid {apps} />
  {:else if $installedApps.loading}
    <Loading text={$t('av.apps.loading')} />
  {:else}
    <p class="muted">{$installedApps.error ? $t('av.apps.dockerUnavailable').replace('{error}', $installedApps.error) : $t('av.git.noneFound')}</p>
  {/if}
</section>

<style>
  .page { display: flex; flex-direction: column; gap: 16px; }
  .header-actions { display: flex; gap: 8px; flex-wrap: wrap; }
  .view-toggle { display: inline-flex; gap: 4px; padding: 3px; border: 1px solid var(--vl-border); border-radius: 10px; }
  .view-toggle .vl-btn[aria-pressed='true'] { background: var(--vl-accent-soft); color: var(--vl-text); font-weight: 700; }
</style>
