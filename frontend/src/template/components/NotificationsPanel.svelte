<script>
  import { Bell, X } from 'lucide-svelte';
  import { notifications } from '../../lib/notifications.js';
  import NotificationList from './NotificationList.svelte';

  export let open = false;
  export let onClose = () => {};
</script>

<svelte:window on:keydown={(e) => { if (open && e.key === 'Escape') onClose(); }} />

{#if open}
  <div class="notif-backdrop" role="presentation" on:click={onClose}></div>
  <section class="notif-panel vl-overlay" aria-label="Notificações">
    <header class="notif-head">
      <strong><Bell size={16} /> Notificações</strong>
      <button class="vl-icon-btn" on:click={onClose} aria-label="Fechar notificações"><X size={16} /></button>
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
    position: fixed; top: 76px; right: max(12px, calc((100vw - 1600px) / 2 + 12px)); width: min(400px, calc(100vw - 24px));
    max-height: calc(100vh - 100px); overflow: auto; z-index: 41; padding: 14px;
    /* Fundo sólido: o desfoque não vale dentro da barra do topo, que já tem o dela. */
    background: var(--vl-surface-solid);
  }
  .notif-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 10px; }
  .notif-head strong { display: flex; align-items: center; gap: 6px; font-size: 14px; }
  .notif-empty { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
</style>
