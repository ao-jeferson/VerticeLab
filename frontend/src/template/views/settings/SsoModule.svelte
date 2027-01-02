<script>
  // Login único (SSO) com Authelia: estado, plano com diff mascarado e aplicar
  // com confirmação. Aplicar grava a configuração; ligar o SSO do painel
  // (VERTICELAB_SSO=1) continua sendo um passo separado e explícito.
  import { onMount } from 'svelte';
  import { KeyRound, RefreshCw } from 'lucide-svelte';
  import { api, apiPost } from '../../../lib/api.js';
  import { t } from '../../../lib/i18n.js';
  import { ssoState, ssoNextStep, canApply } from '../../../lib/sso.js';
  import SettingsBlock from './SettingsBlock.svelte';
  import Loading from '../../../components/Loading.svelte';

  export let onError = () => {};
  export let onInfo = () => {};

  let plan = null;
  let busy = false;
  let error = '';
  let info = '';
  let confirming = false;

  $: state = ssoState(plan);
  $: nextStep = plan ? $t(ssoNextStep(plan)).replace('{domain}', plan.domain || '') : '';

  async function load() {
    error = '';
    try {
      plan = await api('/api/authelia/plan');
    } catch (e) {
      plan = null;
      error = e.message;
    }
  }
  onMount(load);

  async function apply() {
    busy = true; error = ''; info = '';
    try {
      const r = await apiPost('/api/authelia/apply', { confirm: true });
      info = r.message;
      onInfo(r.message);
      confirming = false;
      await load();
    } catch (e) {
      error = e.message;
      onError(e.message);
    } finally { busy = false; }
  }
</script>

<SettingsBlock title={$t('sso.title')} hint={$t('sso.hint')} collapseId="settings-sso">
  <KeyRound slot="icon" size={16} />
  {#if !plan && !error}
    <Loading text={$t('sso.loading')} />
  {:else if plan}
    <p class="state">
      <span class="badge" class:on={state === 'ligado'} class:ready={state === 'pronto'}>{$t(`sso.state.${state}`)}</span>
      {#if plan.domain}<code>auth.{plan.domain}</code>{/if}
    </p>
    <p class="muted">{$t('sso.next')}: {nextStep}</p>
    {#if plan.users_ready?.length}
      <p class="muted">{$t('sso.usersReady')}: {plan.users_ready.join(', ')}</p>
    {/if}
    {#if plan.users_missing?.length}
      <p class="muted warn">{$t('sso.usersMissing')}: {plan.users_missing.join(', ')} — {$t('sso.usersMissingHelp')}</p>
    {/if}
    {#if plan.files?.length}
      <details class="diff">
        <summary>{$t('sso.planDiff')}</summary>
        {#each plan.files as file (file.path)}
          <p class="path"><code>{file.path}</code></p>
          {#if file.diff}<pre>{file.diff}</pre>{:else}<p class="muted">{$t('sso.noChange')}</p>{/if}
        {/each}
        {#if plan.env_keys?.length}
          <p class="muted">{$t('sso.envKeys')}: {plan.env_keys.join(', ')}</p>
        {/if}
      </details>
    {/if}
    <div class="row">
      <button class="vl-btn vl-btn-sm" disabled={busy} on:click={load}><RefreshCw size={14} /> {$t('common.refresh')}</button>
      {#if plan.status === 'plano'}
        {#if confirming}
          <span class="muted">{$t('sso.confirm')}</span>
          <button class="vl-btn vl-btn-primary vl-btn-sm" disabled={busy || !canApply(plan)} on:click={apply}>
            {#if busy}<Loading inline />{/if} {$t('sso.apply')}
          </button>
          <button class="vl-btn vl-btn-sm" disabled={busy} on:click={() => (confirming = false)}>{$t('app.description.cancel')}</button>
        {:else}
          <button class="vl-btn vl-btn-primary vl-btn-sm" disabled={busy || !canApply(plan)} on:click={() => (confirming = true)}>{$t('sso.apply')}</button>
        {/if}
      {/if}
    </div>
    {#if plan.status === 'plano' && !plan.apply_enabled}
      <p class="muted warn">{$t('sso.applyDisabled')}</p>
    {/if}
    <p class="muted">{$t('sso.localHelp')}</p>
  {/if}
  {#if error}<p class="msg-error" role="alert">{error}</p>{/if}
  {#if info}<p class="muted" role="status">{info}</p>{/if}
</SettingsBlock>

<style>
  .state { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin: 0; }
  .badge { padding: 2px 10px; border-radius: 999px; border: 1px solid var(--vl-border); font-size: 12px; font-weight: 600; color: var(--vl-text-muted); transition: color 0.15s ease, border-color 0.15s ease; }
  .badge.ready { color: var(--vl-amber); border-color: var(--vl-amber); }
  .badge.on { color: var(--vl-green); border-color: var(--vl-green); }
  .muted { font-size: 13px; color: var(--vl-text-muted); margin: 0; overflow-wrap: anywhere; }
  .warn { color: var(--vl-amber); }
  .diff summary { cursor: pointer; font-size: 13px; font-weight: 600; min-height: 32px; }
  .diff .path { margin: 8px 0 4px; font-size: 12px; overflow-wrap: anywhere; }
  .diff pre { margin: 0; padding: 10px; border: 1px solid var(--vl-border); border-radius: 10px; font-size: 12px; overflow-x: auto; white-space: pre-wrap; overflow-wrap: anywhere; }
  .row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .row button { min-height: 36px; }
  @media (prefers-reduced-motion: reduce) { .badge { transition: none; } }
</style>
