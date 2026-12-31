<script>
  // Todos os apps, também os sem endereço: é daqui que se abre o painel de controle de cada um.
  import { GitBranch } from 'lucide-svelte';
  import { activeRoute } from '../store.js';
  import { installedApps } from '../../lib/live.js';
  import AppGrid from '../../components/AppGrid.svelte';
  import Loading from '../../components/Loading.svelte';

  // A grade filtra acessórios [C15] e escondidos [C16], com chips para revelar.
  $: apps = $installedApps.data ?? [];
</script>

<div class="head">
  <h1>Apps</h1>
  <button type="button" class="vl-btn vl-btn-sm" on:click={() => activeRoute.set('gitops')}><GitBranch size={14} /> Versões e Git</button>
</div>
{#if apps.length}
  <AppGrid {apps} />
{:else if $installedApps.loading}
  <Loading text="Carregando apps…" />
{:else}
  <p>{$installedApps.error ? `Docker indisponível: ${$installedApps.error}` : 'Nenhum app encontrado.'}</p>
{/if}

<style>
  .head { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
  h1 { margin: 0; font-size: 24px; }
  p { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
</style>
