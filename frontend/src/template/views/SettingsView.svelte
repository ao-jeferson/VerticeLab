<script>
  import { onMount, tick } from 'svelte';
  import { api } from '../../lib/api.js';
  import { t, LANGUAGES } from '../../lib/i18n.js';
  import ConfigModule from './settings/ConfigModule.svelte';
  import SessionModule from './settings/SessionModule.svelte';
  import UsersModule from './settings/UsersModule.svelte';
  import SsoModule from './settings/SsoModule.svelte';
  import ServicesModule from './settings/ServicesModule.svelte';
  import WidgetsModule from './settings/WidgetsModule.svelte';
  import NetworkDiagramModule from './settings/NetworkDiagramModule.svelte';
  import NotificationsModule from './settings/NotificationsModule.svelte';
  import AlertRulesModule from './settings/AlertRulesModule.svelte';
  import CloudflareModule from './settings/CloudflareModule.svelte';
  import EnvModule from './settings/EnvModule.svelte';
  import CredentialsModule from './settings/CredentialsModule.svelte';
  import BackupModule from './settings/BackupModule.svelte';
  import AiModule from './settings/AiModule.svelte';
  import HostModule from './settings/HostModule.svelte';
  import ServersModule from './settings/ServersModule.svelte';
  import TailscaleTerminalModule from './settings/TailscaleTerminalModule.svelte';
  import ResetModule from './settings/ResetModule.svelte';
  import OptionalToolsModule from './settings/OptionalToolsModule.svelte';
  import PwaModule from './settings/PwaModule.svelte';
  import ImportModule from './settings/ImportModule.svelte';
  import AppUpdatesAllModule from './settings/AppUpdatesAllModule.svelte';
  import AppearanceView from './AppearanceView.svelte';
  import { SETTINGS_SECTIONS, SETTINGS_GROUPS, SETTINGS_ALIASES } from '../settings-sections.js';
  import { settingsSection } from '../store.js';
  import { ChevronRight } from 'lucide-svelte';
  import { prefs, toggleSection } from '../../lib/prefs.js';
  import { sectionOpen } from '../../lib/collapse.js';

  // solo: a secao e uma aba do Sistema no redesenho; sem cabecalho nem coluna.
  export let solo = false;
  let users = [];
  let languages = LANGUAGES;
  let me = null;
  let err = '';
  let info = '';

  async function load() {
    try {
      me = await api('/api/auth/me');
      if (me.role !== 'admin') return;
      const data = await api('/api/users');
      users = data.users;
      languages = data.languages;
    } catch (e) {
      err = e.message;
    }
  }

  $: sections = SETTINGS_SECTIONS.filter((s) => !s.admin || me?.role === 'admin');
  // Menu por grupos: cada seção visível cai no seu grupo; o que não tiver grupo vai para 'Outros'.
  $: grouped = (() => {
    const placed = new Set(SETTINGS_GROUPS.flatMap((g) => g.ids));
    const rest = sections.filter((s) => !placed.has(s.id));
    const list = SETTINGS_GROUPS.map((g) => ({ id: g.id, titleKey: g.titleKey, sections: sections.filter((s) => g.ids.includes(s.id)) }));
    if (rest.length) list.push({ id: 'outros', titleKey: 'settings.group.outros', sections: rest });
    return list.filter((g) => g.sections.length);
  })();
  $: wanted = SETTINGS_ALIASES[$settingsSection] ?? $settingsSection;
  $: current = sections.some((s) => s.id === wanted) ? wanted : 'geral';

  function open(id) {
    err = '';
    info = '';
    settingsSection.set(id);
  }

  // Trocar de seção começa do topo, mesmo se a anterior estava carregando ou rolada.
  let shownSection = '';
  $: if (current && current !== shownSection) {
    const first = !shownSection;
    shownSection = current;
    if (!first) tick().then(() => window.scrollTo({ top: 0 }));
  }

  onMount(load);
</script>

<section class="page">
  {#if !solo}
  <div class="page-header">
    <div>
      <h1>{$t('settings.title')}</h1>
      <p>{$t('settings.subtitle')}</p>
    </div>
  </div>
  {/if}

  <div class="settings-layout" class:solo>
    {#if !solo}
    <nav class="sections vl-glass" aria-label={$t('settings.title')}>
      {#each grouped as g (g.id)}
        {@const navId = `settings-nav-${g.id}`}
        {@const navOpen = g.sections.some((s) => s.id === current) || sectionOpen($prefs.collapsedSections, navId, true)}
        <h3 class="group-title">
          <button type="button" class="group-toggle" aria-expanded={navOpen} aria-label={`${navOpen ? $t('grid.collapse') : $t('grid.expand')}: ${$t(g.titleKey)}`} on:click={() => toggleSection(navId, true)}>
            <span class="group-chevron" class:open={navOpen}><ChevronRight size={13} /></span>{$t(g.titleKey)}
          </button>
        </h3>
        {#each g.sections as s (s.id)}
          <button type="button" hidden={!navOpen} class:active={current === s.id} aria-current={current === s.id ? 'page' : undefined} on:click={() => open(s.id)}>
            <svelte:component this={s.icon} size={15} /> {$t(`settings.section.${s.id}`)}
          </button>
        {/each}
      {/each}
    </nav>
    {/if}

    <div class="section-body">
      {#if err}<p class="settings-error" role="alert">{err}</p>{/if}
      {#if info}<p class="settings-info" role="status">{info}</p>{/if}

      {#if current === 'geral'}
        <ConfigModule {languages} onError={(m) => (err = m)} onInfo={(m) => (info = m)} />
        <SessionModule {me} onError={(m) => (err = m)} />
      {:else if current === 'pwa'}
        <PwaModule onError={(m) => (err = m)} onInfo={(m) => (info = m)} />
      {:else if current === 'usuarios'}
        <UsersModule {users} {me} onChange={(list) => (users = list)} onError={(m) => (err = m)} />
      {:else if current === 'sso'}
        <SsoModule onError={(m) => (err = m)} onInfo={(m) => (info = m)} />
      {:else if current === 'servicos'}
        <ServicesModule />
      {:else if current === 'aparencia'}
        <AppearanceView embedded />
      {:else if current === 'rede'}
        <CloudflareModule onError={(m) => (err = m)} onInfo={(m) => (info = m)} />
        <NetworkDiagramModule onError={(m) => (err = m)} onInfo={(m) => (info = m)} />
      {:else if current === 'widgets'}
        <WidgetsModule onError={(m) => (err = m)} />
      {:else if current === 'notificacoes'}
        <NotificationsModule onError={(m) => (err = m)} onInfo={(m) => (info = m)} />
        {#if me?.role === 'admin'}<AlertRulesModule onError={(m) => (err = m)} onInfo={(m) => (info = m)} />{/if}
      {:else if current === 'ferramentas'}
        <OptionalToolsModule onError={(m) => (err = m)} onInfo={(m) => (info = m)} />
      {:else if current === 'ia'}
        <AiModule />
      {:else if current === 'backup'}
        <BackupModule />
      {:else if current === 'atualizar-apps'}
        <AppUpdatesAllModule onError={(m) => (err = m)} onInfo={(m) => (info = m)} />
      {:else if current === 'chaves'}
        <CredentialsModule onError={(m) => (err = m)} onInfo={(m) => (info = m)} />
        <EnvModule onError={(m) => (err = m)} onInfo={(m) => (info = m)} />
      {:else if current === 'hosts'}
        <ServersModule />
        <TailscaleTerminalModule />
      {:else if current === 'servidor'}
        <HostModule part="servidor" onError={(m) => (err = m)} onInfo={(m) => (info = m)} />
      {:else if current === 'armazenamento'}
        <HostModule part="armazenamento" onError={(m) => (err = m)} onInfo={(m) => (info = m)} />
      {:else if current === 'perigo'}
        <p class="danger-note" role="note">{$t('cfg.danger.note')}</p>
        <HostModule part="perigo" onError={(m) => (err = m)} onInfo={(m) => (info = m)} />
        <ResetModule onError={(m) => (err = m)} />
      {:else if current === 'importar'}
        <ImportModule onError={(m) => (err = m)} onInfo={(m) => (info = m)} />
      {/if}
    </div>
  </div>
</section>

<style>
  .page { display: flex; flex-direction: column; gap: 16px; }
  .page-header h1 { margin: 0; font-size: 24px; font-weight: 700; }
  .page-header p { margin: 4px 0 0; font-size: 13px; color: var(--vl-text-muted); }
  .settings-layout { display: grid; grid-template-columns: 200px minmax(0, 1fr); gap: 14px; align-items: start; }
  .settings-layout.solo { grid-template-columns: minmax(0, 1fr); }
  .sections { display: flex; flex-direction: column; gap: 4px; padding: 8px; border-radius: var(--vl-radius-lg); position: sticky; top: 84px; }
  .sections button { display: flex; align-items: center; gap: 8px; padding: 9px 12px; border: 0; border-radius: 10px; background: none; color: var(--vl-text-muted); font: inherit; font-size: 14px; text-align: left; white-space: normal; cursor: pointer; min-height: 40px; }
  .group-title { margin: 10px 12px 2px; font-size: 11px; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase; color: var(--vl-text-muted); }
  .group-title:first-child { margin-top: 2px; }
  .group-toggle { display: inline-flex; align-items: center; gap: 4px; padding: 4px 2px; border: 0; background: none; color: inherit; font: inherit; letter-spacing: inherit; text-transform: inherit; cursor: pointer; min-height: 32px; }
  .group-toggle:focus-visible { outline: 2px solid var(--vl-accent); outline-offset: 2px; border-radius: 6px; }
  .group-chevron { display: flex; transition: transform 0.15s ease; }
  .group-chevron.open { transform: rotate(90deg); }
  .sections button[hidden] { display: none; }
  .sections button:hover { background: var(--vl-surface-hover); color: var(--vl-text); }
  .sections button.active { background: var(--vl-accent-soft); color: var(--vl-accent-text); font-weight: 600; }
  .section-body { display: flex; flex-direction: column; gap: 14px; min-width: 0; }
  .settings-error { color: var(--vl-red); margin: 0; font-size: 13px; }
  .settings-info { color: var(--vl-green); margin: 0; font-size: 13px; }
  .danger-note { margin: 0; padding: 12px 14px; border: 1px solid var(--vl-red); border-radius: var(--vl-radius-lg); color: var(--vl-red); font-size: 13px; }
  @media (max-width: 900px) {
    .settings-layout { grid-template-columns: minmax(0, 1fr); }
    .sections { position: static; flex-direction: row; overflow-x: auto; }
  }
  /* No celular e na prévia do celular, onde a largura da janela não serve de medida. */
  :global(.mobile-shell) .settings-layout { grid-template-columns: minmax(0, 1fr); }
  :global(.mobile-shell) .sections { position: static; display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 150px), 1fr)); gap: 6px; overflow: visible; }
  /* No celular os grupos seguem como títulos que ocupam a linha toda; cada atalho mostra o nome inteiro, sem corte. */
  :global(.mobile-shell) .group-title { grid-column: 1 / -1; display: block; margin: 10px 4px 0; font-size: 12px; font-weight: 600; color: var(--vl-text-muted); text-transform: uppercase; letter-spacing: 0.04em; }
  :global(.mobile-shell) .sections button { flex-direction: row; justify-content: flex-start; gap: 8px; min-height: 44px; padding: 10px 12px; font-size: 13px; white-space: normal; text-align: left; overflow-wrap: break-word; }
</style>
