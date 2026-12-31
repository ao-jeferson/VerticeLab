<script>
  // Apps no computador ([C13]): a mesma grade completa do celular — cards estilo
  // Átrio com ícone, estado e domínio, busca, filtros, Cards/Lista e Organizar.
  // Antes esta tela só existia no celular; no computador, "Apps" caía na lista
  // pobre do GitOps e a Loja ficava escondida no menu do avatar.
  import { t } from '../../lib/i18n.js';
  import { GitBranch, ShoppingBag } from 'lucide-svelte';
  import { activeRoute } from '../store.js';
  import { installedApps, isAdmin } from '../../lib/live.js';
  import { isHidden } from '../../lib/apps.js';
  import { prefs } from '../../lib/prefs.js';
  import AppGrid from '../../components/AppGrid.svelte';
  import Loading from '../../components/Loading.svelte';

  $: apps = ($installedApps.data ?? []).filter((a) => !isHidden(a, $prefs.hidden));
</script>

<section class="page">
  <div class="page-header">
    <div>
      <h1>Apps</h1>
      <p>{apps.length ? `${apps.length} apps` : ''}</p>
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
    <Loading text="Carregando apps…" />
  {:else}
    <p class="muted">{$installedApps.error ? `Docker indisponível: ${$installedApps.error}` : 'Nenhum app encontrado.'}</p>
  {/if}
</section>

<style>
  .page { display: flex; flex-direction: column; gap: 16px; }
  .header-actions { display: flex; gap: 8px; flex-wrap: wrap; }
</style>
