<script>
  // Mais do celular v3: conta, Painel, Sistema e Este aparelho.
  import { ChevronRight, Moon, Sun } from 'lucide-svelte';
  import { activeRoute, settingsSection, themeState } from '../store.js';
  import { appUpdates, health, isAdmin, me, routes, system } from '../../lib/live.js';
  import { locale, t } from '../../lib/i18n.js';

  $: dark = $themeState.mode === 'dark';
  $: updates = ($appUpdates.data?.apps ?? []).filter((u) => u.available).length;
  $: initial = ($me.data?.username || '?').slice(0, 1).toUpperCase();
  $: domain = (() => {
    const host = ($routes.data?.routes ?? []).find((r) => r.host)?.host ?? '';
    return host ? host.split('.').slice(1).join('.') || host : '';
  })();

  function openSettings(section) {
    settingsSection.set(section);
    activeRoute.set('configuracoes');
  }
</script>

<div class="mv-title-row"><h1>{$t('nav.more')}</h1></div>

<button type="button" class="mv-card account" on:click={() => openSettings('geral')}>
  <span class="avatar">{initial}</span>
  <span class="mv-grow">
    <b>{$me.data?.username ?? '—'}</b>
    <span class="mv-sub block">{$me.data?.role === 'admin' ? $t('role.admin') : $t('role.user')} · {$t('mobile.accountSession')}</span>
  </span>
  <ChevronRight size={16} />
</button>

<div class="mv-sec"><span>{$t('mobile.panel')}</span></div>
<div class="mv-listcard">
  <button type="button" class="mv-row" on:click={() => activeRoute.set('inicio-apps')}>
    <span class="mv-grow"><span class="mv-name small">{$t('mobile.homeWidgets')}</span></span><ChevronRight size={16} />
  </button>
  {#if $isAdmin}
    <button type="button" class="mv-row" on:click={() => activeRoute.set('arquivos')}>
      <span class="mv-grow"><span class="mv-name small">{$t('mobile.files')}</span></span><ChevronRight size={16} />
    </button>
  {/if}
  <button type="button" class="mv-row" on:click={() => activeRoute.set('historico')}>
    <span class="mv-grow"><span class="mv-name small">{$t('mobile.historyDeploy')}</span></span><ChevronRight size={16} />
  </button>
  <button type="button" class="mv-row" on:click={() => activeRoute.set('aparencia')}>
    <span class="mv-grow"><span class="mv-name small">{$t('mobile.appearanceLanguage')}</span></span>
    <span class="mv-val">{$t('mobile.languageName')}</span><ChevronRight size={16} />
  </button>
</div>

{#if $isAdmin}
  <div class="mv-sec"><span>{$t('mobile.system')}</span></div>
  <div class="mv-listcard">
    <button type="button" class="mv-row" on:click={() => openSettings('rede')}>
      <span class="mv-grow"><span class="mv-name small">{$t('mobile.serverRoutes')}</span></span>
      {#if domain}<span class="mv-val">{domain}</span>{/if}<ChevronRight size={16} />
    </button>
    <button type="button" class="mv-row" on:click={() => openSettings('servidor')}>
      <span class="mv-grow"><span class="mv-name small">{$t('mobile.hostTerminal')}</span></span>
      <span class="mv-val">tailnet</span><ChevronRight size={16} />
    </button>
    <button type="button" class="mv-row" on:click={() => openSettings('backup')}>
      <span class="mv-grow"><span class="mv-name small">{$t('mobile.backupRestore')}</span></span><ChevronRight size={16} />
    </button>
    <button type="button" class="mv-row" on:click={() => openSettings('servidor')}>
      <span class="mv-grow"><span class="mv-name small">{$t('mobile.panelUpdate')}</span></span>
      {#if updates}<span class="mv-pill amber">{updates} {$t('mobile.newUpdates')}</span>{/if}
      <ChevronRight size={16} />
    </button>
  </div>
{/if}

<div class="mv-sec"><span>{$t('mobile.device')}</span></div>
<div class="mv-listcard">
  <button type="button" class="mv-row" on:click={() => openSettings('pwa')}>
    <span class="mv-grow"><span class="mv-name small">{$t('mobile.installApp')}</span></span><ChevronRight size={16} />
  </button>
  <button type="button" class="mv-row" aria-pressed={!dark} on:click={() => themeState.update((s) => ({ ...s, mode: dark ? 'light' : 'dark' }))}>
    <span class="mv-grow"><span class="mv-name small">{dark ? $t('mobile.lightTheme') : $t('mobile.darkTheme')}</span></span>
    {#if dark}<Sun size={17} />{:else}<Moon size={17} />{/if}
    <ChevronRight size={16} />
  </button>
</div>

<p class="version">VerticeLab v{$health.data?.version ?? '—'}{$system.data?.hostname ? ` · ${$system.data.hostname}` : ''}</p>

<style>
  .account { display: flex; align-items: center; gap: 12px; width: 100%; color: inherit; font: inherit; text-align: left; cursor: pointer; }
  .avatar { width: 42px; height: 42px; border-radius: 50%; background: #27334d; color: #dbe4f5; display: grid; place-items: center; font-size: 17px; font-weight: 700; flex: none; }
  .account b { font-size: 15.5px; }
  .block { display: block; }
  .mv-name.small { font-size: 14px; }
  .version { margin: 16px 0 4px; font-size: 12px; color: #8b96a9; text-align: center; }
</style>
