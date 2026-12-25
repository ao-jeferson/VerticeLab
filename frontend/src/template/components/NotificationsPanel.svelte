<script>
  import { Bell, X, AlertTriangle, Info } from 'lucide-svelte';
  import { notifications } from '../../lib/notifications.js';
  import { formatWhen } from '../../lib/versions.js';

  export let open = false;
  export let onClose = () => {};
</script>

{#if open}
  <div class="notif-backdrop" role="presentation" on:click={onClose}></div>
  <section class="notif-panel vl-glass" aria-label="Notificações">
    <header class="notif-head">
      <strong><Bell size={15} /> Notificações</strong>
      <button class="icon-btn" on:click={onClose} aria-label="Fechar notificações"><X size={15} /></button>
    </header>
    {#if $notifications.length === 0}
      <p class="notif-empty">Nenhuma notificação. Tudo funcionando.</p>
    {:else}
      <ul class="notif-list">
        {#each $notifications as n}
          <li class="notif-item {n.level}">
            {#if n.level === 'alerta'}<AlertTriangle size={14} />{:else}<Info size={14} />{/if}
            <span>{n.text}</span>
            {#if n.time}<time>{formatWhen(n.time)}</time>{/if}
          </li>
        {/each}
      </ul>
    {/if}
  </section>
{/if}

<style>
  .notif-backdrop { position: fixed; inset: 0; z-index: 40; }
  .notif-panel {
    position: fixed; top: 64px; right: 18px; width: min(380px, 92vw);
    max-height: 70vh; overflow: auto; z-index: 41;
    border-radius: var(--vl-radius-lg); padding: 14px;
  }
  .notif-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 10px; }
  .notif-head strong { display: flex; align-items: center; gap: 6px; font-size: 14px; }
  .notif-empty { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  .notif-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; }
  .notif-item { display: flex; align-items: flex-start; gap: 8px; font-size: 13px; }
  .notif-item.alerta { color: var(--vl-red); }
  .notif-item.info { color: var(--vl-text-muted); }
  .notif-item span { flex: 1; }
  .notif-item time { font-size: 11px; color: var(--vl-text-dim); white-space: nowrap; }
</style>
