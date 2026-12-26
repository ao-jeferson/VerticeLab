<script>
  import { AlertTriangle, BellOff, Info, Trash2 } from 'lucide-svelte';
  import { muteApp } from '../../lib/alerts.js';
  import { me } from '../../lib/live.js';
  import { dismiss } from '../../lib/notifications.js';
  import SelectBar from '../../components/SelectBar.svelte';
  import { formatWhen } from '../../lib/versions.js';
  export let items;

  $: isAdmin = $me.data?.role === 'admin';
  // O alerta é o mesmo para todas as contas: só o administrador exclui.
  $: removable = items.filter((n) => n.level !== 'alerta' || isAdmin);
  let selected = [], busy = false;
  let error = '';
  async function remove(list) {
    error = '';
    busy = true;
    try {
      await dismiss(list);
      selected = selected.filter((id) => !list.some((n) => n.id === id));
    } catch (e) { error = e.message; }
    busy = false;
  }
  async function mute(app) {
    error = '';
    try { await muteApp(app, true, 24); } catch (e) { error = e.message; }
  }
</script>

{#if removable.length > 1}
  <div class="notif-bar"><SelectBar ids={removable.map((n) => n.id)} bind:selected {busy} onDelete={(ids) => remove(ids ? removable.filter((n) => ids.includes(n.id)) : removable)} /></div>
{/if}
<ul class="notif-list">
  {#each items as n (n.id)}
    <li class="notif-item {n.level}">
      {#if removable.length > 1 && removable.includes(n)}<input type="checkbox" aria-label={`Marcar ${n.text}`} value={n.id} bind:group={selected} disabled={busy} />{/if}
      <span class="notif-icon">{#if n.level === 'alerta'}<AlertTriangle size={14} />{:else}<Info size={14} />{/if}</span>
      <span class="notif-text">{n.text}</span>
      {#if n.time}<time>{formatWhen(n.time)}</time>{/if}
      {#if isAdmin && n.app}<button type="button" class="vl-icon-btn" title={`Silenciar ${n.app} por 1 dia`} aria-label={`Silenciar ${n.app} por 1 dia`} on:click={() => mute(n.app)}><BellOff size={14} /></button>{/if}
      {#if removable.includes(n)}<button type="button" class="vl-icon-btn" title="Excluir" aria-label={`Excluir ${n.text}`} disabled={busy} on:click={() => remove([n])}><Trash2 size={14} /></button>{/if}
    </li>
  {/each}
</ul>
{#if error}<p role="alert">{error}</p>{/if}

<style>
  .notif-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; }
  .notif-bar { margin-bottom: 10px; }
  .notif-item input { flex: none; margin: 2px 0 0; }
  .notif-item { display: flex; align-items: flex-start; gap: 8px; font-size: 13px; }
  .notif-item.alerta { color: var(--vl-red); }
  .notif-item.info { color: var(--vl-text-muted); }
  p { margin: 8px 0 0; font-size: 13px; color: var(--vl-red); }
  .notif-icon { flex: none; margin-top: 2px; }
  .notif-text { flex: 1; min-width: 0; overflow-wrap: anywhere; }
  .notif-item time { font-size: 11px; color: var(--vl-text-dim); white-space: nowrap; }
</style>
