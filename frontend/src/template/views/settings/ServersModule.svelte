<script>
  // Hosts ligados: estado, apps, agente Periphery, licença por quantidade e
  // cadastro só com endereço da tailnet, com prévia do diff GitOps.
  import { onMount } from 'svelte';
  import { Network, Plus, RefreshCw, Trash2, ArrowUpCircle, Scale, FolderGit2 } from 'lucide-svelte';
  import { api, apiPost } from '../../../lib/api.js';
  import { t, locale } from '../../../lib/i18n.js';
  import { agentHealthKey, agentUpdateAvailable, isTailnetAddress, licenseView, validHostName } from '../../../lib/hosts.js';
  import { isRawNotFound } from '../../../lib/redesenho-nav.js';
  import Loading from '../../../components/Loading.svelte';
  import PasswordDialog from '../../../components/PasswordDialog.svelte';

  let data = null;
  let loading = true;
  let failure = '';
  let error = '';
  let info = '';
  let busy = '';
  let name = '';
  let address = '';
  let plan = null; // prévia do cadastro { diff, can_add, message }
  let licenseDraft = null;
  let licensePlan = null;
  let updatingHost = null;
  let dialogError = '';

  $: hosts = data?.hosts ?? [];
  $: license = licenseView(data?.license);
  $: canPreview = validHostName(name) && isTailnetAddress(address) && license.canAdd;

  const fill = (text, values) =>
    Object.entries(values).reduce((out, [key, value]) => out.replaceAll(`{${key}}`, String(value)), text);
  const when = (epoch) => (epoch ? new Date(epoch * 1000).toLocaleString($locale) : '');

  async function load() {
    loading = true;
    failure = '';
    try {
      data = await api('/api/hosts');
      if (!licenseDraft && data.license) {
        licenseDraft = {
          plan: data.license.plan,
          free_limit: data.license.free_limit,
          paid_limit: data.license.paid_limit ?? '',
        };
      }
    } catch (e) {
      failure = e.message;
    } finally {
      loading = false;
    }
  }

  async function previewAdd() {
    busy = 'preview'; error = ''; info = ''; plan = null;
    try {
      plan = await apiPost('/api/hosts/plan', { name: name.trim(), tailnet_address: address.trim() });
      if (!plan.can_add) error = plan.message;
    } catch (e) { error = e.message; }
    finally { busy = ''; }
  }

  async function confirmAdd() {
    busy = 'add'; error = ''; info = '';
    try {
      const result = await apiPost('/api/hosts', {
        name: name.trim(), tailnet_address: address.trim(), confirm: true,
      });
      info = result.message;
      name = ''; address = ''; plan = null;
      await load();
    } catch (e) { error = e.message; }
    finally { busy = ''; }
  }

  async function remove(host) {
    if (!confirm(fill($t('hosts.removeConfirm'), { name: host.name }))) return;
    busy = host.id; error = ''; info = '';
    try {
      const result = await apiPost(`/api/hosts/${encodeURIComponent(host.id)}`, undefined, 'DELETE');
      info = result.gitops_error ? `${result.message} ${result.gitops_error}` : result.message;
      await load();
    } catch (e) { error = e.message; }
    finally { busy = ''; }
  }

  function licenseBody() {
    return {
      plan: licenseDraft.plan,
      free_limit: Number(licenseDraft.free_limit),
      paid_limit: licenseDraft.paid_limit === '' || licenseDraft.paid_limit == null
        ? null
        : Number(licenseDraft.paid_limit),
    };
  }

  async function previewLicense() {
    busy = 'license-preview'; error = ''; info = ''; licensePlan = null;
    try {
      licensePlan = await apiPost('/api/hosts/license/plan', licenseBody());
    } catch (e) { error = e.message; }
    finally { busy = ''; }
  }

  async function saveLicense() {
    busy = 'license'; error = ''; info = '';
    try {
      const result = await apiPost('/api/hosts/license', { ...licenseBody(), confirm: true }, 'PUT');
      info = result.message;
      licensePlan = null;
      licenseDraft = null;
      await load();
    } catch (e) { error = e.message; }
    finally { busy = ''; }
  }

  async function confirmUpdateAgent(password) {
    const host = updatingHost;
    busy = `agent-${host.id}`; dialogError = '';
    try {
      const result = await apiPost(`/api/hosts/${encodeURIComponent(host.id)}/agent/update`, {
        password, confirm: true,
      });
      info = result.message;
      updatingHost = null;
      await load();
    } catch (e) {
      // A volta automática (rolled_back) chega como erro com a explicação.
      dialogError = e.message;
      await load();
    } finally { busy = ''; }
  }

  onMount(load);
</script>

<div class="panel vl-glass">
  <div class="panel-head">
    <h3><Network size={16} /> {$t('hosts.title')}</h3>
    <button class="vl-btn vl-btn-sm" disabled={loading} on:click={load}>
      <RefreshCw size={14} /> {$t('hosts.retry')}
    </button>
  </div>
  <p class="muted">{$t('hosts.help')}</p>

  {#if loading && !data}
    <Loading text={$t('hosts.loading')} />
  {:else if failure && !data}
    <p class="msg-error" role="alert">{isRawNotFound(failure) ? $t('rd.hosts.unavailable') : failure}</p>
  {:else if data}
    {#if error}<p class="msg-error" role="alert">{error}</p>{/if}
    {#if info}<p class="msg-ok" role="status">{info}</p>{/if}
    {#if !data.available}<p class="msg-warn" role="status">{data.message}</p>{/if}

    <div class="license" aria-label={$t('hosts.licenseTitle')}>
      <span class="license-count">
        <Scale size={15} />
        {#if license.unlimited}
          {fill($t('hosts.licenseUnlimited'), { count: license.count })}
        {:else}
          {fill($t('hosts.licenseUsed'), { count: license.count, limit: license.limit })}
        {/if}
        · {license.plan === 'paid' ? $t('hosts.planPaid') : $t('hosts.planFree')}
      </span>
      {#if license.overLimit}<span class="msg-warn">{$t('hosts.licenseOver')}</span>
      {:else if !license.canAdd}<span class="msg-warn">{$t('hosts.licenseFull')}</span>{/if}
    </div>

    {#if hosts.length}
      <ul class="lista">
        {#each hosts as host (host.id)}
          <li class="item">
            <span class="host-main">
              <span class="host-name"><strong>{host.name}</strong>{host.local ? ` (${$t('hosts.thisHost')})` : ''}<span class="dot" class:on={host.online} aria-hidden="true"></span></span>
              <small class="muted">
                {host.online ? $t('hosts.online') : $t('hosts.offline')}
                {#if host.tailnet_address}· {host.tailnet_address}{/if}
                · {host.apps} {$t('hosts.apps')}{host.app_names?.length ? `: ${host.app_names.join(', ')}` : ''}
                · {host.containers ? `${host.containers.running}/${host.containers.total} ${$t('hosts.containers')}` : $t('hosts.noReading')}
                {#if host.cpu_perc != null}· CPU {host.cpu_perc.toLocaleString($locale, { maximumFractionDigits: 0 })}%{/if}
                {#if host.mem_used_gb != null && host.mem_total_gb != null}· RAM {host.mem_used_gb.toLocaleString($locale, { minimumFractionDigits: 1, maximumFractionDigits: 1 })}/{host.mem_total_gb.toLocaleString($locale, { minimumFractionDigits: 1, maximumFractionDigits: 1 })} GB{/if}
              </small>
              <small class="muted">
                {$t('hosts.agent')}: {$t(agentHealthKey(host))}
                {#if host.agent?.version}· {$t('hosts.agentVersion')} {host.agent.version}{/if}
                {#if host.agent?.target_version}· {$t('hosts.coreVersion')} {host.agent.target_version}{/if}
                {#if host.agent?.last_update}
                  · {$t('hosts.lastUpdate')}: {host.agent.last_update.result} ({when(host.agent.last_update.at)})
                {/if}
              </small>
            </span>
            {#if !host.local}
              <span class="actions">
                <button
                  class="vl-btn vl-btn-sm"
                  disabled={!!busy || !host.online}
                  title={$t('hosts.updateAgentHelp')}
                  on:click={() => { updatingHost = host; dialogError = ''; }}
                >
                  <ArrowUpCircle size={14} /> {$t('hosts.updateAgent')}
                  {#if agentUpdateAvailable(host)}({host.agent.target_version}){/if}
                </button>
                <button class="vl-btn vl-btn-sm" disabled={!!busy} on:click={() => remove(host)}>
                  <Trash2 size={14} /> {$t('hosts.remove')}
                </button>
              </span>
            {/if}
          </li>
        {/each}
      </ul>
    {:else}
      <p class="muted">{$t('hosts.empty')}</p>
    {/if}

    <form class="add" on:submit|preventDefault={previewAdd}>
      <h4>{$t('hosts.addTitle')}</h4>
      <div class="row">
        <input class="vl-input" placeholder={$t('hosts.namePlaceholder')} aria-label={$t('hosts.name')}
          bind:value={name} maxlength="40" autocomplete="off" spellcheck="false" />
        <input class="vl-input grow" placeholder={$t('hosts.addressPlaceholder')} aria-label={$t('hosts.address')}
          bind:value={address} autocomplete="off" autocapitalize="none" spellcheck="false" />
        <button class="vl-btn" type="submit" disabled={!!busy || !canPreview}>
          <Plus size={14} /> {$t('hosts.preview')}
        </button>
      </div>
      <p class="muted">{$t('hosts.addressHelp')}</p>
      {#if plan?.can_add}
        <p class="muted">{plan.message}</p>
        {#if plan.diff}
          <p class="muted">{$t('hosts.diffTitle')} ({plan.file}):</p>
          <pre class="diff">{plan.diff}</pre>
        {/if}
        <div class="row">
          <button class="vl-btn vl-btn-primary" type="button" disabled={!!busy} on:click={confirmAdd}>
            {$t('hosts.confirmAdd')}
          </button>
          <button class="vl-btn" type="button" disabled={!!busy} on:click={() => (plan = null)}>
            {$t('hosts.cancel')}
          </button>
        </div>
      {/if}
    </form>

    {#if licenseDraft}
      <form class="add" on:submit|preventDefault={previewLicense}>
        <h4><Scale size={15} /> {$t('hosts.licenseTitle')}</h4>
        <p class="muted">{$t('hosts.licenseHelp')}</p>
        <div class="row">
          <label class="field">
            <span>{$t('hosts.plan')}</span>
            <select class="vl-select" bind:value={licenseDraft.plan}>
              <option value="free">{$t('hosts.planFree')}</option>
              <option value="paid">{$t('hosts.planPaid')}</option>
            </select>
          </label>
          <label class="field">
            <span>{$t('hosts.freeLimit')}</span>
            <input class="vl-input small" type="number" min="1" max="10000" bind:value={licenseDraft.free_limit} />
          </label>
          <label class="field">
            <span>{$t('hosts.paidLimit')}</span>
            <input class="vl-input small" type="number" min="1" max="10000" bind:value={licenseDraft.paid_limit} />
          </label>
          <button class="vl-btn" type="submit" disabled={!!busy}>{$t('hosts.preview')}</button>
        </div>
        {#if licensePlan}
          <p class="muted">{licensePlan.message}</p>
          {#if licensePlan.diff}
            <p class="muted">{$t('hosts.diffTitle')} ({licensePlan.file}):</p>
            <pre class="diff">{licensePlan.diff}</pre>
          {/if}
          <div class="row">
            <button class="vl-btn vl-btn-primary" type="button" disabled={!!busy} on:click={saveLicense}>
              {$t('hosts.saveLicense')}
            </button>
            <button class="vl-btn" type="button" disabled={!!busy} on:click={() => (licensePlan = null)}>
              {$t('hosts.cancel')}
            </button>
          </div>
        {/if}
      </form>
    {/if}

    {#if data.gitops}
      <p class="muted">
        <FolderGit2 size={14} /> {$t('hosts.gitopsTitle')}:
        {fill($t('hosts.gitopsCount'), { count: data.gitops.host_count, file: data.gitops.file })}
        {#if data.gitops.message} {data.gitops.message}{/if}
      </p>
    {/if}
  {/if}
</div>

{#if updatingHost}
  <PasswordDialog
    title={fill($t('hosts.passwordTitle'), { name: updatingHost.name })}
    text={$t('hosts.passwordHelp')}
    button={$t('hosts.updateAgent')}
    busy={busy === `agent-${updatingHost.id}`}
    error={dialogError}
    onConfirm={confirmUpdateAgent}
    onCancel={() => (updatingHost = null)}
  />
{/if}

<style>
  .panel { padding: 18px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; gap: 12px; }
  .panel-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; }
  .panel-head h3, h4 { margin: 0; display: flex; align-items: center; gap: 8px; font-size: 15px; }
  h4 { font-size: 14px; }
  .lista { margin: 0; padding: 0; list-style: none; display: flex; flex-direction: column; gap: 8px; }
  .item { display: flex; gap: 8px; justify-content: space-between; align-items: flex-start; flex-wrap: wrap; padding: 10px 12px; border: 1px solid var(--vl-border); border-radius: var(--vl-radius-md, 12px); transition: border-color 0.15s ease, background 0.15s ease; }
  .host-name { display: inline-flex; align-items: center; gap: 4px; flex-wrap: wrap; }
  .host-main { display: flex; flex-direction: column; gap: 2px; min-width: 0; overflow-wrap: anywhere; }
  .dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; background: var(--vl-text-muted); margin-left: 6px; }
  .dot.on { background: var(--vl-green); }
  .actions { display: flex; gap: 6px; flex-wrap: wrap; }
  .license { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; font-size: 14px; }
  .license-count { display: inline-flex; gap: 6px; align-items: center; font-weight: 600; }
  .add { display: flex; flex-direction: column; gap: 8px; border-top: 1px solid var(--vl-border); padding-top: 12px; }
  .row { display: flex; gap: 8px; flex-wrap: wrap; align-items: end; }
  .grow { flex: 1; min-width: 200px; }
  .field { display: flex; flex-direction: column; gap: 4px; font-size: 13px; color: var(--vl-text-muted); }
  .small { width: 130px; }
  .diff { margin: 0; padding: 10px 12px; border: 1px solid var(--vl-border); border-radius: var(--vl-radius-md, 12px); font-size: 12px; white-space: pre-wrap; overflow-wrap: anywhere; max-height: 260px; overflow-y: auto; }
  .muted { font-size: 13px; color: var(--vl-text-muted); margin: 0; overflow-wrap: anywhere; }
  .msg-error { color: var(--vl-red); margin: 0; overflow-wrap: anywhere; }
  .msg-ok { color: var(--vl-green); margin: 0; }
  .msg-warn { color: var(--vl-amber); margin: 0; font-size: 13px; }
  @media (prefers-reduced-motion: reduce) {
    .item { transition: none; }
  }
</style>
