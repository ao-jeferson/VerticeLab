<script>
  // Busca geral, aberta por Ctrl+K ou pelo topo: apps, ações, telas, ajustes e apps da Loja.
  import { onDestroy, onMount } from 'svelte';
  import { AppWindow, LayoutGrid, Link2, HardDrive, LogOut, Play, RotateCw, ScrollText, Search, SlidersHorizontal, Square, SquareTerminal, SunMoon, Thermometer } from 'lucide-svelte';
  import SelfhIcon from '../template/components/SelfhIcon.svelte';
  import { navFor, searchScreensRdFor } from '../template/nav.js';
  import { SETTINGS_SECTIONS } from '../template/settings-sections.js';
  import { activeRoute, appPanel, hostDetail, openAppPanel, settingsSection, shortcutForm, storeApp, themeState, widgetsDialog } from '../template/store.js';
  import { api } from '../lib/api.js';
  import { STATES } from '../lib/apps.js';
  import { ACTION_LABELS } from '../lib/app-actions.js';
  import { t } from '../lib/i18n.js';
  import { installedApps, me } from '../lib/live.js';
  import { closeOnBack } from '../lib/layers.js';
  import { search } from '../lib/search.js';
  import { openContainerApp } from '../lib/open-app.js';
  import { catalogQuery } from '../lib/store-install.js';
  import { logout } from '../lib/logout.js';
  export let onClose = () => {};

  let el;
  let query = '';
  let picked = 0;
  let store = [];
  let timer;
  let turn = 0;
  let layer;
  onMount(() => {
    el.showModal();
    layer = closeOnBack(() => el.close());
    return layer.release;
  });
  onDestroy(() => { turn = -1; clearTimeout(timer); });

  $: isAdmin = $me.data?.role === 'admin';

  // Rola até o bloco da tela de Configurações, que pode ainda estar carregando.
  function reveal(title, tries = 20) {
    const heading = [...document.querySelectorAll('.section-body h3')].find((h) => h.textContent.trim() === title);
    if (heading) heading.scrollIntoView({ block: 'center' });
    else if (tries) setTimeout(() => reveal(title, tries - 1), 150);
  }

  const go = (route) => () => activeRoute.set(route);
  const goSettings = (section, title) => () => {
    settingsSection.set(section);
    activeRoute.set('configuracoes');
    if (title) reveal(title);
  };

  function appItems(app) {
    const base = { slug: app.icon, words: app.containers.map((c) => c.name).join(' ') };
    const items = [];
    const canOpen = app.url && app.state !== 'stopped';
    if (canOpen) items.push({ ...base, id: `open:${app.key}`, group: 'App', label: app.name, hint: app.host, run: () => openContainerApp(app, () => openAppPanel(app)) });
    items.push({ ...base, id: `panel:${app.key}`, group: canOpen ? $t('search.groupDetails') : 'App', label: canOpen ? $t('search.detailsOf').replace('{name}', app.name) : app.name, hint: $t(STATES[app.state].labelKey), icon: canOpen ? SlidersHorizontal : null, run: () => openAppPanel(app) });
    if (!isAdmin || !app.containers.length) return items;
    items.push({ id: `logs:${app.key}`, group: $t('search.groupAction'), label: $t('search.logsOf').replace('{name}', app.name), icon: ScrollText, run: () => openAppPanel(app, 'logs') });
    if (!app.platform) {
      const icons = { start: Play, restart: RotateCw, stop: Square };
      for (const action of app.state === 'stopped' ? ['start'] : ['restart', 'stop']) {
        items.push({ id: `${action}:${app.key}`, group: $t('search.groupAction'), label: `${$t(ACTION_LABELS[action][0])} ${app.name}`, icon: icons[action], run: () => openAppPanel(app, 'geral', action) });
      }
      if (app.state !== 'stopped') items.push({ id: `term:${app.key}`, group: $t('search.groupAction'), label: $t('search.terminalOf').replace('{name}', app.name), icon: SquareTerminal, run: () => openAppPanel(app, 'terminal') });
    }
    return items;
  }

  $: redesenho = $themeState.shell === 'redesenho';
  // No redesenho o lancador so lista destino que existe, com a URL de cada um:
  // nada de Deploys/Ajuda/Versoes/Git caindo em outra tela.
  $: screens = redesenho
    ? searchScreensRdFor($me.data?.role).map((n) => ({
        id: `nav:${n.id}`, group: $t('search.groupScreen'), label: $t(n.labelKey),
        hint: n.hash.replace('#', ''), words: n.words, icon: n.icon, start: true,
        run: n.section ? goSettings(n.section) : go(n.route),
      }))
    : navFor($me.data?.role).map((n) => ({ id: `nav:${n.id}`, group: $t('search.groupScreen'), label: $t(n.labelKey), icon: n.icon, start: true, run: go(n.id) }));
  $: settings = SETTINGS_SECTIONS.filter((s) => isAdmin || !s.admin).flatMap((s) => {
    const name = $t(`settings.section.${s.id}`);
    return [
      { id: `set:${s.id}`, group: $t('search.groupSetting'), label: name, hint: $t('settings.title'), icon: s.icon, run: goSettings(s.id) },
      ...s.items.map((i) => ({ id: `set:${s.id}:${i.titleKey}`, group: $t('search.groupSetting'), label: $t(i.titleKey), hint: name, words: i.words, icon: s.icon, run: goSettings(s.id, $t(i.titleKey)) })),
    ];
  });
  $: actions = [
    ...(isAdmin ? [{ id: 'act:shortcut', group: $t('search.groupAction'), label: $t('search.createShortcut'), words: 'link novo adicionar', icon: Link2, start: true, run: () => shortcutForm.set(true) }] : []),
    { id: 'act:home-boards', group: $t('search.groupAction'), label: $t('search.homeBoards'), words: 'board quadro casa midia jogos jellyfin sonarr integracao widget', icon: LayoutGrid, start: true, run: () => activeRoute.set('inicio-apps') },
    { id: 'act:widgets', group: $t('search.groupAction'), label: $t('search.organizeWidgets'), words: 'tempo clima previsão notas anotação adicionar', icon: LayoutGrid, start: true, run: () => widgetsDialog.set({}) },
    { id: 'act:theme', group: $t('search.groupAction'), label: $t('search.toggleTheme'), icon: SunMoon, start: true, run: () => themeState.update((s) => ({ ...s, mode: s.mode === 'dark' ? 'light' : 'dark' })) },
    ...(redesenho ? [{ id: 'act:sign-out', group: $t('search.groupAction'), label: $t('rd.account.signOut'), words: 'sair logout conta encerrar sessao', icon: LogOut, run: logout }] : []),
    { id: 'act:sensors', group: $t('search.groupAction'), label: $t('search.seeSensors'), icon: Thermometer, run: () => hostDetail.set('sensors') },
    { id: 'act:storage', group: $t('search.groupAction'), label: $t('search.seeDisks'), words: 'armazenamento', icon: HardDrive, run: () => hostDetail.set('storage') },
  ];
  $: local = [...($installedApps.data ?? []).flatMap(appItems), ...screens, ...settings, ...actions];
  $: found = search(local, query);
  $: results = [...found, ...store];
  $: if (picked >= results.length) picked = Math.max(results.length - 1, 0);

  // Loja: consulta o catálogo depois de uma pausa na digitação.
  function onInput() {
    picked = 0;
    clearTimeout(timer);
    const mine = ++turn;
    const q = query.trim();
    if (!isAdmin || q.length < 2) { store = []; return; }
    timer = setTimeout(async () => {
      const data = await api(catalogQuery({ q, category: '', page: 1 })).catch(() => null);
      if (mine !== turn) return;
      store = (data?.apps ?? []).slice(0, 5).map((a) => ({
        id: `store:${a.id}`, group: $t('nav.store'), label: $t('search.install').replace('{name}', a.name), hint: a.description, slug: a.id,
        run: () => { storeApp.set(a); activeRoute.set('loja'); },
      }));
    }, 250);
  }

  function choose(item) {
    if (!item) return;
    // Uma janela por vez: a escolha substitui o que estava aberto por baixo.
    layer.leave();
    el.close();
    appPanel.set(null);
    hostDetail.set(null);
    item.run();
  }

  function onKey(e) {
    const step = { ArrowDown: 1, ArrowUp: -1 }[e.key];
    if (step && results.length) {
      e.preventDefault();
      picked = (picked + step + results.length) % results.length;
      requestAnimationFrame(() => el?.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: 'nearest' }));
    } else if (e.key === 'Enter' && !e.isComposing) {
      e.preventDefault();
      choose(results[picked]);
    }
  }
</script>

<!-- svelte-ignore a11y-click-events-have-key-events a11y-no-noninteractive-element-interactions -->
<dialog bind:this={el} aria-label={$t('search.aria')} on:close={onClose} on:click={(e) => e.target === el && el.close()}>
  <div class="field">
    <Search size={17} />
    <!-- svelte-ignore a11y-autofocus -->
    <input autofocus type="text" role="combobox" aria-expanded="true" aria-controls="search-results" aria-activedescendant={results.length ? `search-${picked}` : undefined} aria-label={$t('mobile.search')} placeholder={$t('top.search')} autocomplete="off" autocapitalize="none" spellcheck="false" bind:value={query} on:input={onInput} on:keydown={onKey} />
    <button type="button" on:click={() => el.close()}>Esc</button>
  </div>
  <ul id="search-results" role="listbox" aria-label={$t('search.results')}>
    {#each results as item, i (item.id)}
      <!-- svelte-ignore a11y-click-events-have-key-events -->
      <li id="search-{i}" role="option" aria-selected={i === picked} on:mousemove={() => (picked = i)} on:click={() => choose(item)}>
        <span class="glyph">{#if item.icon}<svelte:component this={item.icon} size={17} />{:else if item.slug}<SelfhIcon slug={item.slug} alt="" size={20} />{:else}<AppWindow size={17} />{/if}</span>
        <span class="label"><span>{item.label}</span>{#if item.hint}<small>{item.hint}</small>{/if}</span>
        <span class="group">{item.group}</span>
      </li>
    {/each}
  </ul>
  {#if !results.length}<p role="status">{$t('search.nothing')} “{query.trim()}”.</p>{/if}
</dialog>

<style>
  dialog { width: min(620px, calc(100vw - 24px)); max-height: min(70vh, 620px); margin: 12vh auto auto; padding: 0; border: 1px solid var(--vl-border-strong); border-radius: 10px; background: var(--vl-surface-solid); color: var(--vl-text); box-shadow: var(--vl-shadow); overflow: hidden; }
  dialog[open] { display: flex; flex-direction: column; }
  dialog::backdrop { background: rgba(0, 0, 0, 0.55); }
  @media (max-width: 600px) { dialog { margin-top: 12px; max-height: calc(100dvh - 24px); } }
  .field { flex: none; display: flex; align-items: center; gap: 10px; padding: 14px 16px; border-bottom: 1px solid var(--vl-border); color: var(--vl-text-muted); }
  input { flex: 1; min-width: 0; border: 0; outline: 0; background: none; color: var(--vl-text); font: inherit; font-size: 16px; }
  .field button { padding: 3px 8px; border: 1px solid var(--vl-border); border-radius: 6px; background: none; color: inherit; font: inherit; font-size: 12px; cursor: pointer; }
  ul { flex: 1; min-height: 0; margin: 0; padding: 8px; list-style: none; overflow-y: auto; }
  li { display: flex; align-items: center; gap: 12px; padding: 9px 10px; border-radius: 10px; cursor: pointer; }
  li[aria-selected='true'] { background: var(--vl-accent-soft); }
  .glyph { flex: none; display: grid; place-items: center; width: 24px; }
  .label { flex: 1; min-width: 0; display: flex; flex-direction: column; font-size: 14px; }
  .label > * { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  small, .group { font-size: 12px; color: var(--vl-text-muted); }
  p { margin: 0; padding: 18px; font-size: 14px; color: var(--vl-text-muted); }
</style>
