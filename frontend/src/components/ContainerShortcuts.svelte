<script>
  // Atalhos de um container na listagem da Operação: Detalhes e Logs abrem o painel do app dele;
  // Configurações abre Configurações > Containers e serviços. Logs só aparece para administrador.
  import { Info, ScrollText, SlidersHorizontal } from 'lucide-svelte';
  import { installedApps, me } from '../lib/live.js';
  import { appOfContainer } from '../lib/apps.js';
  import { activeRoute, openAppPanel, settingsSection } from '../template/store.js';
  export let name;

  $: isAdmin = $me.data?.role === 'admin';
  $: app = appOfContainer($installedApps.data ?? [], name);

  function details() {
    if (app) openAppPanel(app, 'geral');
  }
  function logs() {
    if (app) openAppPanel(app, 'logs', name);
  }
  function settings() {
    settingsSection.set('servicos');
    activeRoute.set('configuracoes');
  }
</script>

<div class="shortcuts">
  <button type="button" class="vl-icon-btn" title={`Detalhes de ${name}`} aria-label={`Detalhes de ${name}`} disabled={!app} on:click|stopPropagation={details}><Info size={14} /></button>
  <button type="button" class="vl-icon-btn" title={`Configurações de ${name}`} aria-label={`Configurações de ${name}`} on:click|stopPropagation={settings}><SlidersHorizontal size={14} /></button>
  {#if isAdmin}
    <button type="button" class="vl-icon-btn" title={`Logs de ${name}`} aria-label={`Logs de ${name}`} disabled={!app} on:click|stopPropagation={logs}><ScrollText size={14} /></button>
  {/if}
</div>

<style>
  .shortcuts { flex: none; display: flex; gap: 4px; }
  button:disabled { opacity: 0.4; cursor: default; }
</style>
