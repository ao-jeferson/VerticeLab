<script>
  import { onMount, onDestroy } from 'svelte';
  import { Server, PackageCheck, Power, RefreshCw, RotateCw, ScrollText } from 'lucide-svelte';
  import { api, apiPost } from '../../../lib/api.js';
  import Loading from '../../../components/Loading.svelte';
  import PasswordDialog from '../../../components/PasswordDialog.svelte';
  import SystemServicesModule from './SystemServicesModule.svelte';
  import DiskUsageModule from './DiskUsageModule.svelte';
  import DockerSpaceModule from './DockerSpaceModule.svelte';

  export let onError = () => {};
  export let onInfo = () => {};

  const ZONES = ['UTC', ...(Intl.supportedValuesOf?.('timeZone') ?? []).filter((z) => z !== 'UTC')];
  // Ações que interrompem o servidor: pedem a senha antes de executar.
  const CONFIRM = {
    install: { title: 'Instalar atualizações', text: 'Se o Docker for atualizado, o painel e os apps param por alguns instantes e voltam sozinhos.', button: 'Instalar agora' },
    autoOn: { title: 'Ligar atualizações automáticas', text: 'O sistema passa a instalar sozinho, todo dia, as correções de segurança e da versão em uso. O servidor não reinicia sozinho.', button: 'Ligar' },
    autoOff: { title: 'Desligar atualizações automáticas', text: 'As correções de segurança só serão instaladas quando alguém pedir.', button: 'Desligar' },
    restart: { title: 'Reiniciar o servidor', text: 'O painel e todos os apps ficam fora do ar até o servidor voltar.', button: 'Reiniciar agora' },
    shutdown: { title: 'Desligar o servidor', text: 'O painel e todos os apps param. Para ligar de novo, é preciso ter acesso ao servidor fora do painel.', button: 'Desligar agora' },
  };

  let host = null;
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
      if (!host) failure = 'Não foi possível ler o servidor. Veja os logs do verticelab-ui.';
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
    return sent;
  }

  async function confirm(secret) {
    const action = asking;
    dialogError = '';
    let sent;
    if (action === 'install') sent = await act(action, '/api/host/updates/install', { password: secret });
    else if (action.startsWith('auto')) sent = await act(action, '/api/host/updates/automatic', { enabled: action === 'autoOn', password: secret }, 'PUT');
    else sent = await act(action, '/api/host/power', { action, password: secret });
    if (sent) asking = '';
  }

  function ask(action) { asking = action; dialogError = ''; }

  const when = (value) => new Date(value).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' });

  onMount(load.bind(null, false));
  onDestroy(() => clearTimeout(timer));

  $: updates = host?.updates;
  $: updating = updates?.state === 'running';
</script>

{#if loading}
  <div class="panel vl-glass"><Loading text="Lendo o servidor…" /></div>
{:else if failure}
  <div class="panel vl-glass">
    <p class="msg-error" role="alert">{failure}</p>
    <div class="row"><button class="vl-btn" on:click={() => { loading = true; load(); }}>Tentar de novo</button></div>
  </div>
{:else}
  <div class="panel vl-glass">
    <div class="panel-head"><h3><Server size={16} /> Servidor</h3></div>
    <p class="muted">{host.os} · kernel {host.kernel}</p>
    <form class="field" on:submit|preventDefault={() => act('hostname', '/api/host/hostname', { hostname }, 'PUT')}>
      <label for="host-name">Nome do servidor</label>
      <div class="row">
        <input id="host-name" class="vl-input grow" bind:value={hostname} maxlength="63" autocomplete="off" spellcheck="false" />
        <button class="vl-btn" disabled={!!busy || !hostname.trim() || hostname.trim() === host.hostname}>
          {#if busy === 'hostname'}<Loading inline />{/if} Salvar
        </button>
      </div>
    </form>
    <form class="field" on:submit|preventDefault={() => act('timezone', '/api/host/timezone', { timezone }, 'PUT')}>
      <label for="host-zone">Fuso horário</label>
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
    <div class="panel-head"><h3><PackageCheck size={16} /> Atualizações do sistema</h3></div>
    {#if !updates.supported}
      <p class="muted">Disponível só em sistemas com apt, como Debian e Ubuntu.</p>
    {:else}
      {#if updating}
        <Loading inline text="Atualização em andamento…" />
      {:else if updates.packages.length}
        <p>{updates.packages.length} {updates.packages.length === 1 ? 'pacote pode ser atualizado' : 'pacotes podem ser atualizados'}.</p>
        <details><summary>Ver pacotes</summary><p class="muted packages">{updates.packages.join(', ')}</p></details>
      {:else}
        <p>Nenhuma atualização pendente na última lista baixada.</p>
      {/if}
      {#if updates.state === 'failed'}<p class="msg-error" role="alert">A última operação falhou. Veja o registro abaixo.</p>{/if}
      {#if updates.state === 'done'}<p class="msg-ok">A última operação terminou sem erros.</p>{/if}
      {#if host.reboot_required && !updating}<p class="msg-warn">Reinicie o servidor para concluir uma atualização já instalada.</p>{/if}
      {#if updates.checked_at}<p class="muted">Lista de {when(updates.checked_at * 1000)}.</p>{/if}
      {#if updates.log.length}<details open={updates.state === 'failed'}><summary>Registro</summary><pre>{updates.log.join('\n')}</pre></details>{/if}
      <div class="row">
        <button class="vl-btn" disabled={!!busy || updating} on:click={() => act('check', '/api/host/updates/check', {})}>
          {#if busy === 'check'}<Loading inline />{:else}<RefreshCw size={14} />{/if} Buscar atualizações
        </button>
        <button class="vl-btn vl-btn-primary" disabled={!!busy || updating || !updates.packages.length} on:click={() => ask('install')}>Instalar atualizações</button>
      </div>
      <div class="row auto">
        <span>Atualizações automáticas: <strong>{updates.automatic ? 'ligadas' : 'desligadas'}</strong></span>
        <button class="vl-btn vl-btn-sm" disabled={!!busy || updating} on:click={() => ask(updates.automatic ? 'autoOff' : 'autoOn')}>{updates.automatic ? 'Desligar' : 'Ligar'}</button>
      </div>
    {/if}
  </div>

  <SystemServicesModule onDone={() => load(true)} />

  <DiskUsageModule />

  <DockerSpaceModule onDone={() => load(true)} />

  <div class="panel vl-glass">
    <div class="panel-head"><h3><Power size={16} /> Energia</h3></div>
    <div class="row">
      <button class="vl-btn vl-btn-danger" disabled={!!busy || updating} on:click={() => ask('restart')}>Reiniciar servidor</button>
      <button class="vl-btn vl-btn-danger" disabled={!!busy || updating} on:click={() => ask('shutdown')}>Desligar servidor</button>
    </div>
  </div>

  {#if asking}
    <PasswordDialog {...CONFIRM[asking]} busy={!!busy} error={dialogError} onConfirm={confirm} onCancel={() => (asking = '')} />
  {/if}

  <div class="panel vl-glass">
    <div class="panel-head"><h3><ScrollText size={16} /> Registro de ações</h3></div>
    {#if host.audit.length}
      <ul class="audit">
        {#each host.audit as a}
          <li><span>{a.action} <span class="muted">· {a.status}</span></span><span class="muted">{a.actor} · {when(a.at)}</span></li>
        {/each}
      </ul>
    {:else}<p class="muted">Nenhuma ação feita no servidor pelo painel.</p>{/if}
  </div>
{/if}

<style>
  .panel { padding: 18px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; gap: 12px; }
  .panel-head h3 { margin: 0; display: flex; align-items: center; gap: 8px; font-size: 15px; }
  p { margin: 0; font-size: 13.5px; }
  .muted { font-size: 13px; color: var(--vl-text-muted); }
  .msg-error { color: var(--vl-red); }
  .msg-ok { color: var(--vl-green); }
  .msg-warn { color: var(--vl-amber); }
  .field { display: flex; flex-direction: column; gap: 6px; font-size: 12.5px; color: var(--vl-text-muted); }
  .row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
  .auto { justify-content: space-between; padding-top: 12px; border-top: 1px solid var(--vl-border); font-size: 13.5px; }
  .grow { flex: 1; min-width: 180px; }
  details { font-size: 13px; }
  summary { cursor: pointer; }
  .packages { margin-top: 6px; overflow-wrap: anywhere; }
  pre { margin: 6px 0 0; font-size: 12px; white-space: pre-wrap; overflow-wrap: anywhere; color: var(--vl-text-muted); }
  .audit { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; font-size: 13px; max-height: 260px; overflow-y: auto; }
  .audit li { display: flex; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
</style>
