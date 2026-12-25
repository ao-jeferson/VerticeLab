<script>
  import { Settings } from 'lucide-svelte';
  import { activeRoute, settingsSection } from '../store.js';
  import { notifications } from '../../lib/notifications.js';
  import { system } from '../../lib/live.js';
  import Loading from '../../components/Loading.svelte';
  import NotificationList from '../components/NotificationList.svelte';

  $: alerts = $notifications.filter((n) => n.level === 'alerta');
  $: recent = $notifications.filter((n) => n.level !== 'alerta');

  function openChannels() {
    settingsSection.set('notificacoes');
    activeRoute.set('configuracoes');
  }
</script>

<div class="head">
  <h1>Alertas</h1>
  <button type="button" class="vl-btn vl-btn-sm" on:click={openChannels}><Settings size={14} /> Canais de aviso</button>
</div>

<section class="card vl-glass">
  <h2>Precisam de atenção</h2>
  {#if alerts.length}
    <NotificationList items={alerts} />
  {:else if $system.loading}
    <Loading text="Verificando…" />
  {:else}
    <p>{$system.error ? `Não foi possível ler o servidor: ${$system.error}` : 'Nenhum alerta agora.'}</p>
  {/if}
</section>

<section class="card vl-glass">
  <h2>Atividade recente</h2>
  {#if recent.length}<NotificationList items={recent} />{:else}<p>Nenhuma atividade registrada.</p>{/if}
</section>

<style>
  .head { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
  h1 { margin: 0; font-size: 24px; }
  h2 { margin: 0; font-size: 15px; }
  p { margin: 0; font-size: 13px; color: var(--vl-text-muted); overflow-wrap: anywhere; }
  .card { display: flex; flex-direction: column; gap: 12px; padding: 14px; border-radius: 16px; }
</style>
