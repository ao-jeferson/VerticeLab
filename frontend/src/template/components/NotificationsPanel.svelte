<script>
  import { Bell, X } from 'lucide-svelte';
  import { notifications } from '../../lib/notifications.js';
  import NotificationList from './NotificationList.svelte';

  export let open = false;
  export let onClose = () => {};
</script>

{#if open}
  <div class="notif-backdrop" role="presentation" on:click={onClose}></div>
  <section class="notif-panel vl-glass" aria-label="Notificações">
    <header class="notif-head">
      <strong><Bell size={16} /> Notificações</strong>
      <button class="icon-btn" on:click={onClose} aria-label="Fechar notificações"><X size={15} /></button>
    </header>
    {#if $notifications.length === 0}
      <p class="notif-empty">Nenhuma notificação. Tudo funcionando.</p>
    {:else}
      <NotificationList items={$notifications} />
    {/if}
  </section>
{/if}

<style>
  .notif-backdrop { position: fixed; inset: 0; z-index: 40; }
  .notif-panel {
    position: fixed; top: 64px; right: 18px; width: min(380px, 92vw);
    max-height: 70vh; overflow: auto; z-index: 41;
    border-radius: var(--vl-radius-lg); padding: 14px;
    /* Fundo sólido: o desfoque não vale dentro da barra do topo, que já tem o dela. */
    background: var(--vl-surface-solid);
  }
  .notif-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 10px; }
  .notif-head strong { display: flex; align-items: center; gap: 6px; font-size: 14px; }
  .icon-btn { display: grid; place-items: center; width: 30px; height: 30px; border-radius: 8px; border: 1px solid var(--vl-border); background: none; color: var(--vl-text); cursor: pointer; }
  .notif-empty { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
</style>
