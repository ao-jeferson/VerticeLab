<script>
  import { Bell, X } from 'lucide-svelte';
  import { markSeen, notifications, unread } from '../../lib/notifications.js';
  import NotificationList from './NotificationList.svelte';

  export let open = false;
  export let onClose = () => {};

  // Ao abrir: as não lidas viram "Novas" e tudo é marcado como visto, então o sino zera.
  // Ao fechar e reabrir, as que eram novas passam para "Anteriores".
  let freshIds = [];
  let wasOpen = false;
  function onOpenChange(isOpen) {
    if (isOpen && !wasOpen) {
      freshIds = $unread.map((n) => n.id);
      markSeen($notifications.map((n) => n.id));
    }
    wasOpen = isOpen;
  }
  $: onOpenChange(open);

  // Enquanto o painel está aberto, o que chega é novo e já conta como visto: o sino não volta a subir.
  $: if (open) {
    const arrived = $unread.map((n) => n.id).filter((id) => !freshIds.includes(id));
    if (arrived.length) {
      freshIds = [...freshIds, ...arrived];
      markSeen(arrived);
    }
  }

  $: fresh = $notifications.filter((n) => freshIds.includes(n.id));
  $: older = $notifications.filter((n) => !freshIds.includes(n.id));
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
      {#if fresh.length}
        <h3 class="notif-group">Novas <span>{fresh.length}</span></h3>
        <NotificationList items={fresh} onNavigate={onClose} />
      {:else}
        <p class="notif-empty">Nenhuma notificação nova.</p>
      {/if}
      {#if older.length}
        <details class="notif-older">
          <summary>Anteriores ({older.length})</summary>
          <NotificationList items={older} onNavigate={onClose} />
        </details>
      {/if}
    {/if}
  </section>
{/if}

<style>
  .notif-backdrop { position: fixed; inset: 0; z-index: 40; }
  .notif-panel {
    position: fixed; top: 72px; right: 14px; width: min(400px, calc(100vw - 24px));
    max-height: calc(100vh - 100px); overflow: auto; z-index: 41; padding: 14px;
    /* Fundo sólido: o desfoque não vale dentro da barra do topo, que já tem o dela. */
    background: var(--vl-surface-solid);
  }
  .notif-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 10px; }
  .notif-head strong { display: flex; align-items: center; gap: 6px; font-size: 14px; }
  .notif-empty { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  .notif-group { display: flex; align-items: center; gap: 6px; margin: 0 0 8px; font-size: 12px; font-weight: 600; color: var(--vl-text-muted); }
  .notif-group span { padding: 0 6px; border-radius: 999px; background: var(--vl-accent-soft); color: var(--vl-accent-text); }
  .notif-older { margin-top: 14px; font-size: 12px; color: var(--vl-text-muted); }
  .notif-older summary { cursor: pointer; margin-bottom: 8px; }
</style>
