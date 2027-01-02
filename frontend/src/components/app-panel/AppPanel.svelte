<script>
  // Painel lateral de um app, aberto por openAppPanel (template/store.js). As abas ficam em tabs.js.
  // <dialog> nativo, como o Modal: Esc fecha, e o foco fica preso e volta para quem abriu.
  import { onMount, tick } from 'svelte';
  import { ExternalLink, X } from 'lucide-svelte';
  import { installedApps, me } from '../../lib/live.js';
  import { STATES } from '../../lib/apps.js';
  import { t } from '../../lib/i18n.js';
  import SelfhIcon from '../../template/components/SelfhIcon.svelte';
  import Loading from '../Loading.svelte';
  import AppActions from './AppActions.svelte';
  import { closeOnBack } from '../../lib/layers.js';
  import { tabsFor } from './tabs.js';
  import { openContainerApp } from '../../lib/open-app.js';
  import { activeRoute } from '../../template/store.js';
  export let appKey;
  export let tab = 'geral';
  export let action = '';
  export let onClose = () => {};

  let el;
  onMount(() => {
    el.showModal();
    return closeOnBack(() => el.close()).release;
  });

  // Entre uma leitura e outra a lista pode falhar ou recriar o container: mantém o último app conhecido.
  let app = null;
  let gone = false;
  $: if ($installedApps.data) {
    const found = $installedApps.data.find((a) => a.key === appKey);
    if (found) app = found;
    gone = !found && !$installedApps.error;
  }
  $: isAdmin = $me.data?.role === 'admin';
  $: tabs = app ? tabsFor(app, isAdmin) : [];
  $: current = tabs.find((t) => t.id === tab) ?? tabs[0];
  let tabsEl;
  // Sem scrollbar visível, a aba ativa precisa entrar na vista sozinha.
  $: if (tabsEl && current) tick().then(() => tabsEl.querySelector('.active')?.scrollIntoView({ block: 'nearest', inline: 'nearest' }));
  $: state = app && STATES[app.state];

  function moveTab(e) {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (!step) return;
    e.preventDefault();
    const next = tabs[(tabs.indexOf(current) + step + tabs.length) % tabs.length];
    tab = next.id;
    el.querySelector(`#app-tab-${next.id}`)?.focus();
  }
</script>

<!-- svelte-ignore a11y-click-events-have-key-events a11y-no-noninteractive-element-interactions -->
<dialog bind:this={el} aria-label={app ? $t('ap.panel.aria').replace('{name}', app.name) : 'App'} on:close={onClose} on:click={(e) => e.target === el && el.close()}>
  <div class="box">
    <header>
      {#if app}
        <span class="icon"><SelfhIcon slug={app.icon} alt="" size={32} /></span>
        <div class="title">
          <h2>{app.name}</h2>
          <span class="state {state.tone}"><span class="vl-dot vl-dot-{state.tone}"></span> {$t(state.labelKey)}</span>
        </div>
      {/if}
      <button type="button" class="close" aria-label={$t('ap.panel.close')} on:click={() => el.close()}><X size={16} /></button>
    </header>

    {#if app}
      <div class="actions">
        {#if app.url && app.state !== 'stopped'}<a class="vl-btn vl-btn-primary" href={app.url} target="_blank" rel="noreferrer" on:click|preventDefault={() => openContainerApp(app, () => {}, true)}><ExternalLink size={14} /> {$t('ap.panel.open')}</a>{/if}
        {#if isAdmin && app.containers.length && !app.platform && !gone}<AppActions {app} first={action} />{/if}
      </div>
      {#if gone}<p class="note" role="status">{$t('ap.panel.gone')}</p>{/if}

      {#if tabs.length > 1}
        <div class="tabs" bind:this={tabsEl} role="tablist" tabindex="-1" aria-label={$t('ap.panel.sections')} on:keydown={moveTab}>
          {#each tabs as item (item.id)}
            <button type="button" role="tab" id="app-tab-{item.id}" aria-selected={item === current} aria-controls="app-tab-body" tabindex={item === current ? 0 : -1} class:active={item === current} on:click={() => (tab = item.id)}>{$t(item.labelKey)}</button>
          {/each}
        </div>
      {/if}
      <div class="body" id="app-tab-body" role={tabs.length > 1 ? 'tabpanel' : undefined} aria-labelledby={tabs.length > 1 ? `app-tab-${current.id}` : undefined}>
        <svelte:component this={current.component} {app} {isAdmin} onTab={(id) => { if (id === 'loja') { el.close(); activeRoute.set('loja'); } else if (tabs.some((x) => x.id === id)) tab = id; }} {...(current.id === 'logs' ? { container: action } : {})} />
      </div>
    {:else if $installedApps.loading}
      <Loading text={$t('ap.panel.loading')} />
    {:else}
      <p class="note">{$installedApps.error ? $t('ap.panel.dockerUnavailable').replace('{error}', $installedApps.error) : $t('ap.panel.notFound')}</p>
    {/if}
  </div>
</dialog>

<style>
  dialog { position: fixed; inset: 12px 12px 12px auto; width: min(560px, calc(100vw - 24px)); height: auto; max-width: none; max-height: none; margin: 0; padding: 0; border: 1px solid var(--vl-border-strong); border-radius: 10px; background: var(--vl-surface-solid); color: var(--vl-text); box-shadow: var(--vl-shadow); overflow: hidden; }
  dialog[open] { animation: slide 0.18s ease-out; }
  dialog::backdrop { background: rgba(0, 0, 0, 0.55); }
  @keyframes slide { from { transform: translateX(24px); opacity: 0; } }
  @media (prefers-reduced-motion: reduce) { dialog[open] { animation: none; } }
  @media (max-width: 600px) { dialog { inset: 0; width: 100vw; border: 0; border-radius: 0; } }
  .box { display: flex; flex-direction: column; gap: 14px; height: 100%; padding: 18px; }
  header { display: flex; align-items: center; gap: 12px; }
  .icon { flex: none; display: grid; place-items: center; width: 48px; height: 48px; border-radius: 10px; background: var(--vl-surface-hover); }
  .title { flex: 1; min-width: 0; }
  h2 { margin: 0 0 3px; font-size: 18px; overflow-wrap: anywhere; }
  .state { display: inline-flex; align-items: center; gap: 6px; font-size: 13px; }
  .state.green { color: var(--vl-green); }
  .state.red { color: var(--vl-red); }
  .state.blue { color: var(--vl-text-muted); }
  .state.amber { color: var(--vl-amber); }
  .close { flex: none; margin-left: auto; display: grid; place-items: center; width: 36px; height: 36px; border-radius: 9px; border: 1px solid var(--vl-border); background: none; color: var(--vl-text); cursor: pointer; }
  .close:hover { background: var(--vl-surface-hover); }
  .actions { display: flex; flex-wrap: wrap; gap: 8px; }
  .actions a { text-decoration: none; }
  .tabs { display: flex; flex: none; gap: 4px; padding: 4px; border: 1px solid var(--vl-border); border-radius: 10px; overflow-x: auto; scrollbar-width: none; }
  .tabs::-webkit-scrollbar { display: none; }
  .tabs button { flex: 1; padding: 8px 12px; border: 0; border-radius: 8px; background: none; color: var(--vl-text-muted); font: inherit; font-size: 13px; white-space: nowrap; cursor: pointer; }
  .tabs button:hover { color: var(--vl-text); }
  .tabs button.active { background: var(--vl-accent-soft); color: var(--vl-accent-text); font-weight: 600; }
  .body { flex: 1; min-height: 0; overflow-y: auto; }
  .note { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
</style>
