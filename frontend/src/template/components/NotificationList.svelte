<script>
  // Notificações agrupadas [C2]: repetição do mesmo assunto vira um grupo ×N,
  // seções por categoria, detalhe com origem e estado atual, e atalho para a
  // tela onde resolver. Marcar/excluir/silenciar valem para o grupo inteiro.
  import { AlertOctagon, AlertTriangle, ArrowUpRight, BellOff, Check, ChevronDown, Info, KeyRound, Megaphone, Trash2, Wrench } from 'lucide-svelte';
  import { muteApp } from '../../lib/alerts.js';
  import { installedApps, me } from '../../lib/live.js';
  import { dismiss, groupNotifications, markSeen, notificationOrigin, notificationTarget, seenIds, TYPE_LABEL_KEYS } from '../../lib/notifications.js';
  import { t, locale } from '../../lib/i18n.js';
  import { STATES } from '../../lib/apps.js';
  import SelectBar from '../../components/SelectBar.svelte';
  import Collapsible from '../../components/Collapsible.svelte';
  import { countBadge } from '../../lib/collapse.js';
  import { formatWhen } from '../../lib/versions.js';
  import { activeRoute, gitopsApp, hostDetail, openAppPanel, settingsSection } from '../store.js';
  export let items;
  export let onNavigate = () => {};

  const ICONS = { alerta: AlertTriangle, erro: AlertOctagon, aviso: Megaphone, auth: KeyRound, setup: Wrench, info: Info };
  const ORDER = ['erro', 'alerta', 'auth', 'aviso', 'setup', 'info'];

  $: isAdmin = $me.data?.role === 'admin';
  // O alerta é o mesmo para todas as contas: só o administrador exclui.
  $: removable = items.filter((n) => n.level !== 'alerta' || isAdmin);
  $: groups = groupNotifications(items);
  $: sections = ORDER
    .map((type) => ({ type, groups: groups.filter((g) => (g.type ?? 'info') === type) }))
    .filter((s) => s.groups.length);
  let selected = [], busy = false, error = '', open = {};
  const groupRemovable = (g) => g.items.filter((n) => removable.includes(n));
  const groupChecked = (g) => groupRemovable(g).length > 0 && groupRemovable(g).every((n) => selected.includes(n.id));
  function toggleGroup(g, checked) {
    const ids = groupRemovable(g).map((n) => n.id);
    selected = checked ? [...new Set([...selected, ...ids])] : selected.filter((id) => !ids.includes(id));
  }
  async function remove(list) {
    if (list.length > 1 && !confirm($t('notif.deleteMany').replace('{count}', list.length))) return;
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
  const findApp = (name) => ($installedApps.data ?? []).find((a) => a.key === name || a.id === name || a.name === name);
  function go(g) {
    const t = notificationTarget(g);
    if (!t) return;
    const app = t.app ? findApp(t.app) : null;
    if (app && t.tab) openAppPanel(app, t.tab);
    else if (t.route === 'gitops') { if (t.app) gitopsApp.set(t.app); activeRoute.set('gitops'); }
    else if (t.route === 'configuracoes') { settingsSection.set(t.section || 'geral'); activeRoute.set('configuracoes'); }
    else if (t.route) { activeRoute.set(t.route); if (t.host) hostDetail.set(t.host); }
    else if (app) openAppPanel(app, 'logs');
    else activeRoute.set('operacao');
    onNavigate();
  }
</script>

{#if removable.length > 1}
  <div class="notif-bar"><SelectBar ids={removable.map((n) => n.id)} bind:selected {busy} onDelete={(ids) => remove(ids ? removable.filter((n) => ids.includes(n.id)) : removable)} /></div>
{/if}
{#each sections as section (section.type)}
  <Collapsible id={`notif-${section.type}`} title={$t(TYPE_LABEL_KEYS[section.type])} badge={countBadge(section.groups.reduce((sum, g) => sum + g.count, 0))} forceOpen={section.type === 'erro' || section.type === 'alerta'}>
  <ul class="notif-list">
    {#each section.groups as g (g.subject)}
      {@const type = g.type ?? 'info'}
      {@const origin = notificationOrigin(g)}
      {@const target = notificationTarget(g)}
      {@const appNow = origin.app ? findApp(origin.app) : null}
      <li class="notif-item type-{type}" class:unread={g.items.some((n) => !$seenIds.has(n.id))}>
        <div class="notif-row">
          {#if removable.length > 1 && groupRemovable(g).length}<input type="checkbox" aria-label={$t('notif.mark').replace('{name}', g.text)} checked={groupChecked(g)} disabled={busy} on:change={(e) => toggleGroup(g, e.currentTarget.checked)} />{/if}
          <span class="notif-icon" aria-hidden="true"><svelte:component this={ICONS[type] ?? Info} size={14} /></span>
          <span class="notif-body">
            <span class="notif-text">{g.text}{#if g.count > 1} <span class="notif-count">×{g.count}</span>{/if}</span>
            <span class="notif-meta">{$t(TYPE_LABEL_KEYS[type] ?? 'notif.type.info')}{g.count > 1 ? ` · ${$t('notif.first')} ${formatWhen(g.first, undefined, false, $locale)} · ${$t('notif.last')} ${formatWhen(g.latest, undefined, false, $locale)}` : g.latest ? ` · ${formatWhen(g.latest, undefined, false, $locale)}` : ''}</span>
          </span>
          <button type="button" class="vl-icon-btn" aria-expanded={!!open[g.subject]} aria-controls={`det-${g.subject}`} aria-label={$t('notif.seeDetails').replace('{name}', g.text)} title={$t('notif.details')} on:click={() => toggle(g.subject)}>
            <ChevronDown size={14} class={open[g.subject] ? 'turn' : ''} />
          </button>
          {#if g.items.some((n) => !$seenIds.has(n.id))}<button type="button" class="vl-icon-btn" title={$t('notif.markRead')} aria-label={$t('notif.markReadName').replace('{name}', g.text)} on:click={() => markSeen(g.items.map((n) => n.id))}><Check size={14} /></button>{/if}
          {#if isAdmin && origin.app}<button type="button" class="vl-icon-btn" title={$t('notif.muteDay').replace('{name}', origin.app)} aria-label={$t('notif.muteDay').replace('{name}', origin.app)} on:click={() => mute(origin.app)}><BellOff size={14} /></button>{/if}
          {#if groupRemovable(g).length}<button type="button" class="vl-icon-btn" title={g.count > 1 ? $t('notif.deleteGroup').replace('{count}', g.count) : $t('notif.delete')} aria-label={$t('notif.deleteName').replace('{name}', g.text)} disabled={busy} on:click={() => remove(groupRemovable(g))}><Trash2 size={14} /></button>{/if}
        </div>
        {#if open[g.subject]}
          <dl id={`det-${g.subject}`} class="notif-detail">
            <dt>{$t('notif.fieldType')}</dt><dd>{$t(TYPE_LABEL_KEYS[type] ?? 'notif.type.info')}{g.kindLabelKey ? ` · ${$t(g.kindLabelKey)}` : ''}</dd>
            {#if origin.app}<dt>App</dt><dd>{appNow?.name ?? origin.app}{#if appNow?.name && appNow.name !== origin.app} <span class="notif-slug">{origin.app}</span>{/if}{appNow ? ` · ${$t('notif.now')}: ${STATES[appNow.state] ? $t(STATES[appNow.state].labelKey) : appNow.state}` : ''}</dd>{/if}
            {#if origin.user}<dt>{$t('notif.fieldUser')}</dt><dd>{origin.user}</dd>{/if}
            {#if origin.ip}<dt>{$t('notif.fieldOrigin')}</dt><dd>{origin.ip}</dd>{/if}
            {#if g.count > 1}
              <dt>{$t('notif.fieldOccurrences')}</dt>
              <dd>{g.count} {$t('notif.times')} · {$t('notif.first')} {formatWhen(g.first, undefined, true, $locale)} · {$t('notif.last')} {formatWhen(g.latest, undefined, true, $locale)}</dd>
            {:else if g.latest}
              <dt>{$t('notif.fieldWhen')}</dt><dd>{formatWhen(g.latest, undefined, true, $locale)}</dd>
            {/if}
            {#if g.detail}<dt>{$t('notif.fieldDetail')}</dt><dd>{g.detail}</dd>{/if}
          </dl>
          {#if g.count > 1}
            <ul class="notif-occurrences">
              {#each g.items as n (n.id)}<li>{formatWhen(n.time, undefined, true, $locale)}</li>{/each}
            </ul>
          {/if}
          {#if target}
            <button type="button" class="vl-btn vl-btn-sm notif-go" on:click={() => go(g)}>{$t(target.labelKey).replace('{name}', target.labelName ?? '')} <ArrowUpRight size={13} /></button>
          {/if}
        {/if}
      </li>
    {/each}
  </ul>
  </Collapsible>
{/each}
{#if error}<p role="alert">{error}</p>{/if}

<style>
  .notif-section { display: flex; align-items: center; gap: 6px; margin: 12px 0 6px; font-size: 11px; font-weight: 700; letter-spacing: .04em; text-transform: uppercase; color: var(--vl-text-muted); }
  .notif-section:first-of-type { margin-top: 0; }
  .notif-section span { padding: 0 6px; border-radius: 999px; background: var(--vl-inset); color: var(--vl-text-dim); }
  .notif-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; }
  .notif-bar { margin-bottom: 10px; }
  .notif-item.unread .notif-text { font-weight: 650; }
  .notif-slug { color: var(--vl-text-dim); font-size: 11px; }
  .notif-item { border-radius: 10px; padding: 8px 8px 8px 10px; background: var(--vl-inset); border-left: 3px solid var(--tone, var(--vl-text-dim)); }
  .notif-row { display: flex; align-items: flex-start; gap: 8px; font-size: 13px; }
  .notif-row input { flex: none; margin: 4px 0 0; width: 18px; height: 18px; }
  .notif-icon { flex: none; margin-top: 2px; color: var(--tone, var(--vl-text-dim)); }
  .notif-body { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
  .notif-text { overflow-wrap: anywhere; color: var(--vl-text); }
  .notif-count { padding: 0 6px; border-radius: 999px; background: var(--vl-accent-soft); color: var(--vl-accent-text); font-size: 11px; font-weight: 700; white-space: nowrap; }
  .notif-meta { font-size: 11px; color: var(--tone, var(--vl-text-dim)); }
  :global(.notif-row .turn) { transform: rotate(180deg); }
  .notif-detail { margin: 8px 0 2px; display: grid; grid-template-columns: max-content 1fr; gap: 4px 10px; font-size: 12px; }
  .notif-detail dt { color: var(--vl-text-dim); }
  .notif-detail dd { margin: 0; overflow-wrap: anywhere; color: var(--vl-text); }
  .notif-occurrences { margin: 6px 0 0; padding-left: 16px; font-size: 12px; color: var(--vl-text-muted); max-height: 120px; overflow: auto; }
  .notif-go { margin-top: 8px; min-height: 36px; }
  .type-alerta { --tone: var(--vl-amber); }
  .type-erro { --tone: var(--vl-red); }
  .type-aviso { --tone: var(--vl-accent-text); }
  .type-auth { --tone: var(--vl-blue); }
  .type-setup { --tone: var(--vl-green); }
  .type-info { --tone: var(--vl-text-muted); }
  p { margin: 8px 0 0; font-size: 13px; color: var(--vl-red); }
</style>
