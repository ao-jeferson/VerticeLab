<script>
  import { AlertOctagon, AlertTriangle, BellOff, ChevronDown, Info, KeyRound, Megaphone, Trash2, Wrench } from 'lucide-svelte';
  import { muteApp } from '../../lib/alerts.js';
  import { me } from '../../lib/live.js';
  import { dismiss, TYPE_LABELS } from '../../lib/notifications.js';
  import SelectBar from '../../components/SelectBar.svelte';
  import { formatWhen } from '../../lib/versions.js';
  export let items;

  const ICONS = { alerta: AlertTriangle, erro: AlertOctagon, aviso: Megaphone, auth: KeyRound, setup: Wrench, info: Info };

  $: isAdmin = $me.data?.role === 'admin';
  // O alerta é o mesmo para todas as contas: só o administrador exclui.
  $: removable = items.filter((n) => n.level !== 'alerta' || isAdmin);
  let selected = [], busy = false, error = '', open = {};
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
  function toggle(id) { open = { ...open, [id]: !open[id] }; }
</script>

{#if removable.length > 1}
  <div class="notif-bar"><SelectBar ids={removable.map((n) => n.id)} bind:selected {busy} onDelete={(ids) => remove(ids ? removable.filter((n) => ids.includes(n.id)) : removable)} /></div>
{/if}
<ul class="notif-list">
  {#each items as n (n.id)}
    {@const type = n.type ?? 'info'}
    <li class="notif-item type-{type}">
      <div class="notif-row">
        {#if removable.length > 1 && removable.includes(n)}<input type="checkbox" aria-label={`Marcar ${n.text}`} value={n.id} bind:group={selected} disabled={busy} />{/if}
        <span class="notif-icon" aria-hidden="true"><svelte:component this={ICONS[type] ?? Info} size={14} /></span>
        <span class="notif-body">
          <span class="notif-type">{TYPE_LABELS[type] ?? 'Informação'}</span>
          <span class="notif-text">{n.text}</span>
          {#if n.time}<time>{formatWhen(n.time)}</time>{/if}
        </span>
        <button type="button" class="vl-icon-btn" aria-expanded={!!open[n.id]} aria-controls={`det-${n.id}`} aria-label={`Ver detalhes: ${n.text}`} title="Detalhes" on:click={() => toggle(n.id)}>
          <ChevronDown size={14} class={open[n.id] ? 'turn' : ''} />
        </button>
        {#if isAdmin && n.app}<button type="button" class="vl-icon-btn" title={`Silenciar ${n.app} por 1 dia`} aria-label={`Silenciar ${n.app} por 1 dia`} on:click={() => mute(n.app)}><BellOff size={14} /></button>{/if}
        {#if removable.includes(n)}<button type="button" class="vl-icon-btn" title="Excluir" aria-label={`Excluir ${n.text}`} disabled={busy} on:click={() => remove([n])}><Trash2 size={14} /></button>{/if}
      </div>
      {#if open[n.id]}
        <dl id={`det-${n.id}`} class="notif-detail">
          <dt>Tipo</dt><dd>{TYPE_LABELS[type] ?? 'Informação'}{n.kindLabel ? ` · ${n.kindLabel}` : ''}</dd>
          {#if n.app}<dt>App</dt><dd>{n.app}</dd>{/if}
          {#if n.time}<dt>Quando</dt><dd>{formatWhen(n.time, undefined, true)}</dd>{/if}
          {#if n.detail}<dt>Ação</dt><dd>{n.action}</dd><dt>Detalhe</dt><dd>{n.detail}</dd>{/if}
          {#if !n.detail}<dt>Mensagem</dt><dd>{n.text}</dd>{/if}
        </dl>
      {/if}
    </li>
  {/each}
</ul>
{#if error}<p role="alert">{error}</p>{/if}

<style>
  .notif-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; }
  .notif-bar { margin-bottom: 10px; }
  .notif-item { border-radius: 10px; padding: 8px 8px 8px 10px; background: var(--vl-inset); border-left: 3px solid var(--tone, var(--vl-text-dim)); }
  .notif-row { display: flex; align-items: flex-start; gap: 8px; font-size: 13px; }
  .notif-row input { flex: none; margin: 4px 0 0; }
  .notif-icon { flex: none; margin-top: 2px; color: var(--tone, var(--vl-text-dim)); }
  .notif-body { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
  .notif-type { font-size: 11px; font-weight: 600; color: var(--tone, var(--vl-text-dim)); text-transform: uppercase; letter-spacing: 0.04em; }
  .notif-text { overflow-wrap: anywhere; color: var(--vl-text); }
  .notif-body time { font-size: 11px; color: var(--vl-text-dim); }
  :global(.notif-row .turn) { transform: rotate(180deg); }
  .notif-detail { margin: 8px 0 2px; display: grid; grid-template-columns: max-content 1fr; gap: 4px 10px; font-size: 12px; }
  .notif-detail dt { color: var(--vl-text-dim); }
  .notif-detail dd { margin: 0; overflow-wrap: anywhere; color: var(--vl-text); }
  .type-alerta { --tone: var(--vl-amber); }
  .type-erro { --tone: var(--vl-red); }
  .type-aviso { --tone: var(--vl-accent-text); }
  .type-auth { --tone: var(--vl-blue); }
  .type-setup { --tone: var(--vl-green); }
  .type-info { --tone: var(--vl-text-muted); }
  p { margin: 8px 0 0; font-size: 13px; color: var(--vl-red); }
</style>
