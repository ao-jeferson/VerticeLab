<script>
  // Atalhos de um container na listagem da Operação: Detalhes e Logs abrem o painel do app dele;
  // Configurações abre Configurações > Containers e serviços. Logs só aparece para administrador.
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
  <button type="button" class="vl-btn vl-btn-sm" title={`Detalhes de ${name}`} disabled={!app} on:click|stopPropagation={details}>Detalhes</button>
  <button type="button" class="vl-btn vl-btn-sm" title={`Configurações de ${name}`} on:click|stopPropagation={settings}>Configurações</button>
  {#if isAdmin}
    <button type="button" class="vl-btn vl-btn-sm" title={`Logs de ${name}`} disabled={!app} on:click|stopPropagation={logs}>Logs</button>
  {/if}
</div>

<style>
  .shortcuts { flex: none; display: flex; flex-wrap: wrap; gap: 6px; justify-content: flex-end; }
  button:disabled { opacity: 0.4; cursor: default; }
</style>
