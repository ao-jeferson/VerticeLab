<script>
  // Alertas (#/alertas): a única lista. O sino é o único contador; abrir aqui
  // marca como visto, igual ao painel do sino. Reusa a lista existente.
  import { onMount } from 'svelte';
  import NotificationList from '../components/NotificationList.svelte';
  import { markSeen, notifications } from '../../lib/notifications.js';
  import { t } from '../../lib/i18n.js';

  onMount(() => markSeen($notifications.map((n) => n.id)));
  $: if ($notifications.length) markSeen($notifications.map((n) => n.id));
</script>

<section class="page">
  <div class="page-header">
    <div><h1>{$t('rd.alerts.title')}</h1></div>
  </div>
  {#if $notifications.length === 0}
    <p class="muted">{$t('notif.empty')}</p>
  {:else}
    <NotificationList items={$notifications} />
  {/if}
</section>

<style>
  .page { display: flex; flex-direction: column; gap: 16px; max-width: 860px; }
  .muted { color: var(--vl-text-muted); font-size: 13px; }
</style>
