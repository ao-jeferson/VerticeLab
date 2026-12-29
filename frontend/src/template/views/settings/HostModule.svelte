<script>
  import { t } from '../../../lib/i18n.js';
  import { onMount, onDestroy } from 'svelte';
  import { Server, PackageCheck, Power, RefreshCw, RotateCw, ScrollText, Download } from 'lucide-svelte';
  import { api, apiPost } from '../../../lib/api.js';
  import Loading from '../../../components/Loading.svelte';
  import PasswordDialog from '../../../components/PasswordDialog.svelte';
  import SystemServicesModule from './SystemServicesModule.svelte';
  import DiskUsageModule from './DiskUsageModule.svelte';
  import DockerSpaceModule from './DockerSpaceModule.svelte';
  import CleanupModule from './CleanupModule.svelte';
  import HostTuningModule from './HostTuningModule.svelte';
  import HostStorageModule from './HostStorageModule.svelte';
  import ReleaseNotesModule from './ReleaseNotesModule.svelte';
  import CertsPortsModule from './CertsPortsModule.svelte';
  import OrphansModule from './OrphansModule.svelte';
  import LogsSizeModule from './LogsSizeModule.svelte';
  import ChecksModule from './ChecksModule.svelte';
  import ServersModule from './ServersModule.svelte';

  export let onError = () => {};
  export let onInfo = () => {};

  const ZONES = ['UTC', ...(Intl.supportedValuesOf?.('timeZone') ?? []).filter((z) => z !== 'UTC')];
  // Ações que interrompem o servidor: pedem a senha antes de executar.
  const CONFIRM = {
    install: { title: $t('host.installUpdates'), text: $t('host.dockerNote'), button: $t('host.installNow') },
    autoOn: { title: $t('host.autoOn'), text: $t('host.autoOnHelp'), button: $t('common.on') },
    autoOff: { title: $t('host.autoOff'), text: $t('host.autoOffHelp'), button: $t('common.off') },
    panelInstall: { title: $t('host.updateVerticelab'), text: $t('host.updateVerticelabHelp'), button: $t('host.updateNow') },
    restart: { title: $t('host.rebootServer'), text: $t('host.rebootHelp'), button: $t('host.rebootNow') },
    shutdown: { title: $t('host.shutdownServer'), text: $t('host.shutdownHelp'), button: $t('host.shutdownNow') },
  };

  let host = null;
  let panel = null;
  let panelTimer;
  let panelBusy = false;
  let loading = true;
  let failure = '';
  let hostname = '';
  let timezone = '';
  let busy = '';
  let asking = '';
  let dialogError = '';
  let timer;

  async function load(keepDrafts = false) {
    clearTimeout(timer);
    try {
      host = await api('/api/host/admin');
      failure = '';
      if (!keepDrafts) { hostname = host.hostname; timezone = host.timezone; }
    } catch (e) {
      // Durante a atualização o painel pode reiniciar: mantém o último estado e tenta de novo.
      if (!host) failure = $t('host.readError');
    } finally { loading = false; }
    if (host?.updates.state === 'running') timer = setTimeout(() => load(true), 5000);
  }

  async function act(name, path, body, method = 'POST') {
    busy = name;
    onError(''); onInfo('');
    let sent = false;
    try {
      const r = await apiPost(path, body, method);
      sent = true;
      onInfo(r.message);
    } catch (e) { if (asking) dialogError = e.message; else onError(e.message); }
    finally { busy = ''; }
    // Ao reiniciar ou desligar, o servidor deixa de responder: não consulta de novo.
    if (!(sent && path === '/api/host/power')) await load(!sent);
    if (path.startsWith('/api/host/panel-update')) await loadPanel();
    return sent;
  }

  async function confirm(secret) {
    const action = asking;
    dialogError = '';
    let sent;
    if (action === 'install') sent = await act(action, '/api/host/updates/install', { password: secret });
    else if (action === 'panelInstall') sent = await act(action, '/api/host/panel-update/install', { password: secret, tag: panel.ultima.tag });
    else if (action.startsWith('auto')) sent = await act(action, '/api/host/updates/automatic', { enabled: action === 'autoOn', password: secret }, 'PUT');
    else sent = await act(action, '/api/host/power', { action, password: secret });
    if (sent) asking = '';
  }

  function ask(action) { asking = action; dialogError = ''; }

  // Durante a troca o painel some por instantes: mantém a última leitura e tenta de novo.
  async function loadPanel() {
    clearTimeout(panelTimer);
    try { panel = await api('/api/host/panel-update'); } catch (e) { /* o painel pode estar reiniciando */ }
    if (panel?.atualizacao?.estado === 'executando') panelTimer = setTimeout(loadPanel, 5000);
  }

  async function checkPanel() {
    panelBusy = true;
    onError(''); onInfo('');
    try {
      panel = await apiPost('/api/host/panel-update/check', {}, 'POST');
    } catch (e) { onError(e.message); }
    finally { panelBusy = false; }
    await loadPanel();
  }

  const PANEL_STATES = {
    concluida: 'ok',
    revertida: 'warn',
    interrompida: 'error',
    falhou: 'error',
    falhou_reverter: 'error',
  };

  const when = (value) => new Date(value).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' });

  onMount(() => { load(false); loadPanel(); });
  onDestroy(() => { clearTimeout(timer); clearTimeout(panelTimer); });

  $: updates = host?.updates;
  $: updating = updates?.state === 'running';
</script>

{#if loading}
  <div class="panel vl-glass"><Loading text={$t('host.reading')} /></div>
{:else if failure}
  <div class="panel vl-glass">
    <p class="msg-error" role="alert">{failure}</p>
    <div class="row"><button class="vl-btn" on:click={() => { loading = true; load(); }}>Tentar de novo</button></div>
  </div>
{:else}
  <div class="panel vl-glass">
    <div class="panel-head"><h3><Server size={16} /> {$t('host.server')}</h3></div>
    <p class="muted">{host.os} · kernel {host.kernel}</p>
    <form class="field" on:submit|preventDefault={() => act('hostname', '/api/host/hostname', { hostname }, 'PUT')}>
      <label for="host-name">{$t('host.serverName')}</label>
      <div class="row">
        <input id="host-name" class="vl-input grow" bind:value={hostname} maxlength="63" autocomplete="off" spellcheck="false" />
        <button class="vl-btn" disabled={!!busy || !hostname.trim() || hostname.trim() === host.hostname}>
          {#if busy === 'hostname'}<Loading inline />{/if} Salvar
        </button>
      </div>
    </form>
    <form class="field" on:submit|preventDefault={() => act('timezone', '/api/host/timezone', { timezone }, 'PUT')}>
      <label for="host-zone">{$t('host.timezone')}</label>
      <div class="row">
        <input id="host-zone" class="vl-input grow" list="host-zones" bind:value={timezone} autocomplete="off" spellcheck="false" />
        <datalist id="host-zones">{#each ZONES as z}<option value={z}></option>{/each}</datalist>
        <button class="vl-btn" disabled={!!busy || !timezone.trim() || timezone.trim() === host.timezone}>
          {#if busy === 'timezone'}<Loading inline />{/if} Salvar
        </button>
      </div>
    </form>
  </div>

  <div class="panel vl-glass">
    <div class="panel-head"><h3><PackageCheck size={16} /> {$t('host.updateHost')}</h3></div>
    {#if !updates.supported}
      <p class="muted">{$t('host.aptOnly')}</p>
    {:else}
      {#if updating}
        <Loading inline text={$t('host.updating')} />
      {:else if updates.packages.length}
        <p>{updates.packages.length} {updates.packages.length === 1 ? 'pacote pode ser atualizado' : 'pacotes podem ser atualizados'}.</p>
        <details><summary>{$t('host.seePackages')}</summary><p class="muted packages">{updates.packages.join(', ')}</p></details>
      {:else}
        <p>{$t('host.noPending')}</p>
      {/if}
      {#if updates.state === 'failed'}<p class="msg-error" role="alert">{$t('host.installFailed')}</p>{/if}
      {#if updates.state === 'done'}<p class="msg-ok">{$t('host.installOk')}</p>{/if}
      {#if host.reboot_required && !updating}
        <p class="msg-warn">{$t('host.rebootNeeded')}</p>
        <div class="row">
          <button class="vl-btn vl-btn-danger" disabled={!!busy || updating} on:click={() => ask('restart')}>{$t('host.rebootNow')}</button>
        </div>
      {/if}
      {#if updates.checked_at}<p class="muted">Lista de {when(updates.checked_at * 1000)}.</p>{/if}
      {#if updates.log.length}<details open={updates.state === 'failed'}><summary>{$t('host.log')}</summary><pre>{updates.log.join('\n')}</pre></details>{/if}
      <div class="row">
        <button class="vl-btn" disabled={!!busy || updating} on:click={() => act('check', '/api/host/updates/check', {})}>
          {#if busy === 'check'}<Loading inline />{:else}<RefreshCw size={14} />{/if} Buscar atualizações
        </button>
        <button class="vl-btn vl-btn-primary" disabled={!!busy || updating || !updates.packages.length} on:click={() => ask('install')}>{$t('host.installUpdates')}</button>
      </div>
      <div class="row auto">
        <span>{$t('host.autoLabel')} <strong>{updates.automatic ? 'ligadas' : 'desligadas'}</strong></span>
        <button class="vl-btn vl-btn-sm" disabled={!!busy || updating} on:click={() => ask(updates.automatic ? 'autoOff' : 'autoOn')}>{updates.automatic ? $t('common.off') : $t('common.on')}</button>
      </div>
    {/if}
  </div>

  <SystemServicesModule onDone={() => load(true)} />

  <DiskUsageModule />

  <DockerSpaceModule onDone={() => load(true)} />
  <CleanupModule onDone={() => load(true)} />

  <HostTuningModule onDone={() => load(true)} />

  <HostStorageModule onDone={() => load(true)} />

  <div class="panel vl-glass">
    <div class="panel-head"><h3><Power size={16} /> {$t('host.power')}</h3></div>
    <div class="row">
      <button class="vl-btn vl-btn-danger" disabled={!!busy || updating} on:click={() => ask('restart')}>{$t('host.restartServer')}</button>
      <button class="vl-btn vl-btn-danger" disabled={!!busy || updating} on:click={() => ask('shutdown')}>{$t('host.shutdownServerShort')}</button>
    </div>
  </div>

  {#if panel}
    <div class="panel vl-glass">
      <div class="panel-head"><h3><Download size={16} /> {$t('host.updateVerticelabShort')}</h3></div>
      <p>{$t('host.inUse')} <strong>{panel.versao}</strong>{#if panel.ultima} · última: <strong>{panel.ultima.tag}</strong>{/if}</p>
      {#if !panel.clone_git}
        <p class="msg-warn">{$t('host.noGit')}</p>
      {:else}
        {#if panel.atualizacao?.estado === 'executando'}
          <Loading inline text={`Atualizando para ${panel.atualizacao.versao_nova}: ${panel.atualizacao.passo || 'começando'}`} />
        {:else if panel.atualizacao?.estado && PANEL_STATES[panel.atualizacao.estado]}
          <p class="msg-{PANEL_STATES[panel.atualizacao.estado]}" role={PANEL_STATES[panel.atualizacao.estado] === 'error' ? 'alert' : undefined}>
            {#if panel.atualizacao.estado === 'concluida'}Atualizado para {panel.atualizacao.versao_nova} em {when(panel.atualizacao.terminada_em)}.
            {:else if panel.atualizacao.estado === 'revertida'}A atualização para {panel.atualizacao.versao_nova} não deu certo. O painel voltou à versão {panel.atualizacao.versao_anterior}. {panel.atualizacao.erro}
            {:else if panel.atualizacao.estado === 'interrompida'}A última atualização parou no meio. {panel.atualizacao.erro}
            {:else if panel.atualizacao.estado === 'falhou_reverter'}A atualização falhou e o painel não voltou sozinho. A cópia está em {panel.atualizacao.copia}. {panel.atualizacao.erro}
            {:else}Não atualizou para {panel.atualizacao.versao_nova}. {panel.atualizacao.erro}{/if}
          </p>
          {#if panel.atualizacao.apps_sumiram?.length}<p class="msg-warn">Estes containers não estavam rodando depois da troca: {panel.atualizacao.apps_sumiram.join(', ')}.</p>{/if}
        {/if}
        {#if panel.disponivel && panel.atualizacao?.estado !== 'executando'}
          <p>{$t('host.newVersion')} <strong>{panel.ultima.nome}</strong>. {#if panel.ultima.link}<a href={panel.ultima.link} target="_blank" rel="noopener">{$t('host.seeChanges')}</a>{/if}</p>
          {#if panel.ultima.notas}<details><summary>{$t('host.releaseNotes')}</summary><pre>{panel.ultima.notas}</pre></details>{/if}
        {:else if panel.ultima && panel.atualizacao?.estado !== 'executando'}
          <p class="muted">{$t('host.upToDate')}</p>
        {/if}
        {#if panel.erro}<p class="msg-warn">{panel.erro}</p>{/if}
        {#if panel.verificada_em}<p class="muted">Verificado em {when(panel.verificada_em)}.</p>{/if}
        {#if panel.atualizacao?.passos?.length}<details><summary>{$t('host.log')}</summary><pre>{panel.atualizacao.passos.join('\n')}</pre></details>{/if}
        <div class="row">
          <button class="vl-btn" disabled={!!busy || panelBusy || panel.atualizacao?.estado === 'executando'} on:click={checkPanel}>
            {#if panelBusy}<Loading inline />{:else}<RefreshCw size={14} />{/if} Verificar agora
          </button>
          {#if panel.disponivel && panel.atualizacao?.estado !== 'executando'}
            <button class="vl-btn vl-btn-primary" disabled={!!busy} on:click={() => ask('panelInstall')}>Atualizar para {panel.ultima.tag}</button>
          {/if}
        </div>
      {/if}
    </div>
  {/if}

  <CertsPortsModule />

  <OrphansModule />

  <LogsSizeModule />

  <ChecksModule />

  <ServersModule />

  <ReleaseNotesModule />

  {#if asking}
    <PasswordDialog {...CONFIRM[asking]} busy={!!busy} error={dialogError} onConfirm={confirm} onCancel={() => (asking = '')} />
  {/if}

  <div class="panel vl-glass">
    <div class="panel-head"><h3><ScrollText size={16} /> {$t('host.actionLog')}</h3></div>
    {#if host.audit.length}
      <ul class="audit">
        {#each host.audit as a}
          <li><span>{a.action} <span class="muted">· {a.status}</span></span><span class="muted">{a.actor} · {when(a.at)}</span></li>
        {/each}
      </ul>
    {:else}<p class="muted">{$t('host.noActions')}</p>{/if}
  </div>
{/if}

<style>
  .panel { padding: 18px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; gap: 12px; }
  .panel-head h3 { margin: 0; display: flex; align-items: center; gap: 8px; font-size: 15px; }
  p { margin: 0; font-size: 14px; }
  .muted { font-size: 13px; color: var(--vl-text-muted); }
  .msg-error { color: var(--vl-red); }
  .msg-ok { color: var(--vl-green); }
  .msg-warn { color: var(--vl-amber); }
  .field { display: flex; flex-direction: column; gap: 6px; font-size: 13px; color: var(--vl-text-muted); }
  .row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
  .auto { justify-content: space-between; padding-top: 12px; border-top: 1px solid var(--vl-border); font-size: 14px; }
  .grow { flex: 1; min-width: 180px; }
  details { font-size: 13px; }
  summary { cursor: pointer; }
  .packages { margin-top: 6px; overflow-wrap: anywhere; }
  pre { margin: 6px 0 0; font-size: 12px; white-space: pre-wrap; overflow-wrap: anywhere; color: var(--vl-text-muted); }
  .audit { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; font-size: 13px; max-height: 260px; overflow-y: auto; }
  .audit li { display: flex; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
</style>
