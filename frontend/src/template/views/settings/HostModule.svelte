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
  import UnionModule from './UnionModule.svelte';
  import ReleaseNotesModule from './ReleaseNotesModule.svelte';
  import CertsPortsModule from './CertsPortsModule.svelte';
  import OrphansModule from './OrphansModule.svelte';
  import LogsSizeModule from './LogsSizeModule.svelte';
  import ChecksModule from './ChecksModule.svelte';
  import ServersModule from './ServersModule.svelte';
  import PanelRoutesModule from './PanelRoutesModule.svelte';
  import TailscaleTerminalModule from './TailscaleTerminalModule.svelte';
  import SettingsBlock from './SettingsBlock.svelte';
  import Collapsible from '../../../components/Collapsible.svelte';
  import { countBadge } from '../../../lib/collapse.js';

  export let part = 'servidor';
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
  let atualizandoPainel = false;
  let progressoPainel = '';
  let painelInicio = 0;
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
    else if (action === 'panelInstall') {
      // Não usa act(): a resposta chega antes de o painel parar, e a tela precisa travar e acompanhar a troca.
      busy = action;
      try {
        await apiPost('/api/host/panel-update/install', { password: secret, tag: panel.ultima.tag });
      } catch (e) { dialogError = e.message; return; }
      finally { busy = ''; }
      asking = '';
      atualizandoPainel = true;
      painelInicio = Date.now();
      progressoPainel = 'Iniciando a atualização';
      loadPanel();
      return;
    }
    else if (action.startsWith('auto')) sent = await act(action, '/api/host/updates/automatic', { enabled: action === 'autoOn', password: secret }, 'PUT');
    else sent = await act(action, '/api/host/power', { action, password: secret });
    if (sent) asking = '';
  }

  function ask(action) { asking = action; dialogError = ''; }

  async function saveIdentity() {
    if (hostname.trim() !== host.hostname) {
      if (!await act('identity', '/api/host/hostname', { hostname: hostname.trim() }, 'PUT')) return;
    }
    if (timezone.trim() !== host.timezone) await act('identity', '/api/host/timezone', { timezone: timezone.trim() }, 'PUT');
  }

  // Enquanto o painel troca de versão, a tela fica travada com o progresso até o servidor voltar.
  // Durante a troca o painel some por instantes: a leitura falha e tenta de novo sem perder o estado.
  const PAINEL_ESPERA_MAX = 20 * 60 * 1000;

  async function voltaAoLogin() {
    clearTimeout(panelTimer);
    atualizandoPainel = false;
    painelInicio = 0;
    await fetch('/api/auth/logout', { method: 'POST', credentials: 'same-origin' }).catch(() => null);
    window.location.reload();
  }

  function mensagemFalha(a) {
    if (a.estado === 'revertida') return `A atualização para ${a.versao_nova} não deu certo. O painel voltou à versão ${a.versao_anterior}. ${a.erro}`;
    if (a.estado === 'falhou_reverter') return `A atualização falhou e o painel não voltou sozinho. A cópia está em ${a.copia}. ${a.erro}`;
    if (a.estado === 'interrompida') return `A última atualização parou no meio. ${a.erro}`;
    return `Não atualizou para ${a.versao_nova}. ${a.erro}`;
  }

  async function loadPanel() {
    clearTimeout(panelTimer);
    let lido = false;
    try {
      panel = await api('/api/host/panel-update');
      lido = true;
    } catch (e) {
      // Sessão encerrada: a troca já terminou e o login volta a ser pedido.
      if (e.status === 401 || e.status === 403) return voltaAoLogin();
    }
    const a = panel?.atualizacao;
    if (a?.estado === 'executando' || (atualizandoPainel && !lido)) {
      if (!atualizandoPainel) { atualizandoPainel = true; painelInicio = Date.now(); }
      if (Date.now() - painelInicio > PAINEL_ESPERA_MAX) {
        atualizandoPainel = false;
        onError('A atualização está demorando mais que o normal. Recarregue a página e veja o registro abaixo.');
        return;
      }
      progressoPainel = a ? `Atualizando para ${a.versao_nova}: ${a.passo || 'começando'}` : 'Aguardando o painel voltar';
      panelTimer = setTimeout(loadPanel, 3000);
      return;
    }
    if (atualizandoPainel && lido) {
      atualizandoPainel = false;
      painelInicio = 0;
      if (a?.estado === 'concluida') return voltaAoLogin();
      onError(mensagemFalha(a));
    }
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
{#if part === 'servidor'}
  <SettingsBlock collapseId="settings-host-server" title={$t('host.server')} hint="Nome e fuso horário do servidor, como aparecem no painel e nas notificações.">
    <svelte:fragment slot="icon"><Server size={16} /></svelte:fragment>
    <p class="muted">{host.os} · kernel {host.kernel}</p>
    <form on:submit|preventDefault={saveIdentity}>
      <div class="field">
        <label for="host-name">{$t('host.serverName')}</label>
        <input id="host-name" class="vl-input grow" bind:value={hostname} maxlength="63" autocomplete="off" spellcheck="false" />
      </div>
      <div class="field">
        <label for="host-zone">{$t('host.timezone')}</label>
        <input id="host-zone" class="vl-input grow" list="host-zones" bind:value={timezone} autocomplete="off" spellcheck="false" />
        <datalist id="host-zones">{#each ZONES as z}<option value={z}></option>{/each}</datalist>
      </div>
      <div class="row">
        <button class="vl-btn vl-btn-primary" disabled={!!busy || !hostname.trim() || !timezone.trim() || (hostname.trim() === host.hostname && timezone.trim() === host.timezone)}>
          {#if busy === 'identity'}<Loading inline />{/if} Salvar nome e fuso
        </button>
      </div>
    </form>
  </SettingsBlock>

  <SettingsBlock collapseId="settings-host-update" defaultOpen={false} title={$t('host.updateHost')} hint="Pacotes do sistema operacional. Nada é instalado sem você confirmar.">
    <svelte:fragment slot="icon"><PackageCheck size={16} /></svelte:fragment>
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
  </SettingsBlock>

{/if}
  {#if part === 'armazenamento'}<SystemServicesModule onDone={() => load(true)} />{/if}

  {#if part === 'armazenamento'}<DiskUsageModule />{/if}

  {#if part === 'armazenamento'}<DockerSpaceModule onDone={() => load(true)} />{/if}
  {#if part === 'armazenamento'}<CleanupModule onDone={() => load(true)} />{/if}

  {#if part === 'armazenamento'}<HostTuningModule onDone={() => load(true)} />{/if}

  {#if part === 'armazenamento'}<HostStorageModule onDone={() => load(true)} />{/if}
  {#if part === 'armazenamento'}<UnionModule onDone={() => load(true)} />{/if}

{#if part === 'perigo'}
  <SettingsBlock collapseId="settings-host-power" title={$t('host.power')} hint="Reinicia ou desliga o servidor. Pede a senha antes.">
    <svelte:fragment slot="icon"><Power size={16} /></svelte:fragment>
    <div class="row">
      <button class="vl-btn vl-btn-danger" disabled={!!busy || updating} on:click={() => ask('restart')}>{$t('host.restartServer')}</button>
      <button class="vl-btn vl-btn-danger" disabled={!!busy || updating} on:click={() => ask('shutdown')}>{$t('host.shutdownServerShort')}</button>
    </div>
  </SettingsBlock>
{/if}

  {#if part === 'servidor' && panel}
    <SettingsBlock collapseId="settings-host-verticelab" title={$t('host.updateVerticelabShort')} hint="Versão em uso e a mais nova. A troca volta sozinha se der errado.">
      <svelte:fragment slot="icon"><Download size={16} /></svelte:fragment>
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
        {#if panel.atualizacao?.salvo}
          <details class="salvo" open>
            <summary>Alterações salvas antes da atualização</summary>
            <p>Salvei na branch <strong>{panel.atualizacao.salvo.branch}</strong>, commit {panel.atualizacao.salvo.commit}. A cópia do diff fica em <code>{panel.atualizacao.salvo.copia}</code>. Nada foi apagado.</p>
            <ul>{#each panel.atualizacao.salvo.arquivos as arquivo}<li><code>{arquivo}</code></li>{/each}</ul>
          </details>
        {/if}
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
    </SettingsBlock>
  {/if}

  {#if part === 'servidor'}<CertsPortsModule />{/if}

  {#if part === 'armazenamento'}<OrphansModule />{/if}

  {#if part === 'armazenamento'}<LogsSizeModule />{/if}

  {#if part === 'armazenamento'}<ChecksModule />{/if}

  {#if part === 'servidor'}<ServersModule /><TailscaleTerminalModule /><PanelRoutesModule />{/if}

  {#if part === 'servidor'}<ReleaseNotesModule />{/if}

  {#if atualizandoPainel}
    <div class="troca-painel" role="alertdialog" aria-modal="true" aria-busy="true" aria-live="polite" aria-labelledby="troca-painel-titulo">
      <div class="troca-caixa vl-glass">
        <Loading />
        <h3 id="troca-painel-titulo">Atualizando o VerticeLab</h3>
        <p>{progressoPainel}</p>
        <p class="muted">Não feche esta página. Quando terminar, o painel pede o login de novo.</p>
      </div>
    </div>
  {/if}

  {#if asking}
    <PasswordDialog {...CONFIRM[asking]} busy={!!busy} error={dialogError} onConfirm={confirm} onCancel={() => (asking = '')} />
  {/if}

  {#if part === 'servidor'}<div class="panel vl-glass">
    <Collapsible id="host-acoes" title={$t('host.actionLog')} badge={countBadge(host.audit.length)} defaultOpen={false}>
      <ScrollText size={16} slot="icon" />
    {#if host.audit.length}
      <ul class="audit">
        {#each host.audit as a}
          <li><span>{a.action} <span class="muted">· {a.status}</span></span><span class="muted">{a.actor} · {when(a.at)}</span></li>
        {/each}
      </ul>
    {:else}<p class="muted">{$t('host.noActions')}</p>{/if}
    </Collapsible>
  </div>{/if}
{/if}

<style>
  .troca-painel { position: fixed; inset: 0; z-index: 60; display: grid; place-items: center; padding: 16px; background: rgba(0, 0, 0, 0.7); cursor: progress; }
  .troca-caixa { width: min(420px, 100%); padding: 24px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; align-items: center; gap: 12px; text-align: center; }
  .troca-caixa h3 { margin: 0; font-size: 16px; }
  .troca-caixa p { margin: 0; font-size: 14px; }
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
