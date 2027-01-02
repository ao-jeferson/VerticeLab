<script>
  // Apps no computador ([C13]): a mesma grade completa do celular — cards estilo
  // Átrio com ícone, estado e domínio, busca, filtros, Cards/Lista e Organizar.
  // Antes esta tela só existia no celular; no computador, "Apps" caía na lista
  // pobre do GitOps e a Loja ficava escondida no menu do avatar.
  import { t } from '../../lib/i18n.js';
  import { GitBranch, ShoppingBag } from 'lucide-svelte';
  import { activeRoute } from '../store.js';
  import { installedApps, isAdmin } from '../../lib/live.js';
  import AppGrid from '../../components/AppGrid.svelte';
  import Loading from '../../components/Loading.svelte';

  // A grade filtra acessórios [C15] e escondidos [C16], com chips para revelar.
  $: apps = $installedApps.data ?? [];
</script>

<section class="page">
  <div class="page-header">
    <div>
      <h1>Apps</h1>
      <p>{apps.length ? $t('av.apps.count').replace('{count}', apps.length) : ''}</p>
    </div>
    <div class="header-actions">
      {#if $isAdmin}
        <button type="button" class="vl-btn" on:click={() => activeRoute.set('loja')}><ShoppingBag size={14} /> {$t('nav.store')}</button>
      {/if}
      <button type="button" class="vl-btn" on:click={() => activeRoute.set('gitops')}><GitBranch size={14} /> {$t('nav.versionsGit')}</button>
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
</style>
