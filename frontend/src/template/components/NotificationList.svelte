<script>
  import { AlertTriangle, Info } from 'lucide-svelte';
  import { formatWhen } from '../../lib/versions.js';
  export let items;
</script>

<ul class="notif-list">
  {#each items as n}
    <li class="notif-item {n.level}">
      <span class="notif-icon">{#if n.level === 'alerta'}<AlertTriangle size={14} />{:else}<Info size={14} />{/if}</span>
      <span class="notif-text">{n.text}</span>
      {#if n.time}<time>{formatWhen(n.time)}</time>{/if}
    </li>
  {/each}
</ul>

<style>
  .notif-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; }
  .notif-item { display: flex; align-items: flex-start; gap: 8px; font-size: 13px; }
  .notif-item.alerta { color: var(--vl-red); }
  .notif-item.info { color: var(--vl-text-muted); }
  .notif-icon { flex: none; margin-top: 2px; }
  .notif-text { flex: 1; min-width: 0; overflow-wrap: anywhere; }
  .notif-item time { font-size: 11px; color: var(--vl-text-dim); white-space: nowrap; }
</style>
