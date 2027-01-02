<script>
  // Sistema → Hosts (#/sistema/hosts): página de verdade, não desvio para
  // outra tela. Reusa a visão de servidores, os hosts ligados e o terminal
  // por host que já existiam em Configurações → Hosts.
  import ServersOverview from '../../components/ServersOverview.svelte';
  import ServersModule from './settings/ServersModule.svelte';
  import TailscaleTerminalModule from './settings/TailscaleTerminalModule.svelte';
  import { me } from '../../lib/live.js';
  import { t } from '../../lib/i18n.js';

  $: admin = $me.data?.role === 'admin';
</script>

<section class="page">
  <div class="page-header">
    <div>
      <h1>{$t('nav.hosts')}</h1>
      <p>{$t('rd.hosts.help')}</p>
    </div>
  </div>
  {#if admin}
    <ServersOverview always />
    <ServersModule />
    <TailscaleTerminalModule />
  {:else}
    <p class="muted" role="status">{$t('rd.hosts.adminOnly')}</p>
  {/if}
</section>

<style>
  .page { display: flex; flex-direction: column; gap: 16px; }
  .page-header h1 { margin: 0; font-size: 24px; font-weight: 700; }
  .page-header p { margin: 4px 0 0; font-size: 13px; color: var(--vl-text-muted); }
  .muted { color: var(--vl-text-muted); font-size: 13px; }
</style>
