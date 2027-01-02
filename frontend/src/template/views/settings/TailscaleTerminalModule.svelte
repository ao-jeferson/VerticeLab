<script>
  // Terminal SSH para hosts da tailnet. A lista vem do Tailscale do host do
  // painel; o destino nunca é digitado aqui. Senha do painel a cada abertura.
  import { onDestroy, onMount, tick } from 'svelte';
  import { Copy, KeyRound, RefreshCw, SquareTerminal, Trash2 } from 'lucide-svelte';
  import '@xterm/xterm/css/xterm.css';
  import { api, apiPost } from '../../../lib/api.js';
  import { t } from '../../../lib/i18n.js';
  import { canOpenTerminal, hostAddress, sortHosts, validSshPort, validSshUser } from '../../../lib/tailscale-terminal.js';
  import { isRawNotFound } from '../../../lib/redesenho-nav.js';
  import Loading from '../../../components/Loading.svelte';

  let data = null;
  let sessions = { active: [], recent: [] };
  let loading = true;
  let busy = '';
  let error = '';
  let info = '';
  let drafts = {};
  let password = '';
  let keyText = '';
  let selected = null;
  let phase = 'closed'; // closed | opening | open
  let screen;
  let socket = null;
  let term = null;
  let observer = null;

  async function load() {
    loading = true;
    try {
      data = await api('/api/tailscale/hosts');
      data.hosts = sortHosts(data.hosts);
      drafts = Object.fromEntries(data.hosts.map((h) => [h.id, { user: h.ssh_user ?? '', port: h.ssh_port ?? 22 }]));
      sessions = await api('/api/tailscale/sessions').catch(() => sessions);
    } catch (e) {
      error = e.message;
    } finally {
      loading = false;
    }
  }

  async function act(name, run, message) {
    busy = name; error = ''; info = '';
    try {
      await run();
      password = ''; keyText = '';
      info = message;
      await load();
    } catch (e) {
      error = e.message;
    } finally {
      busy = '';
    }
  }

  const generate = () => act('generate',
    () => apiPost('/api/tailscale/key/generate', { password }),
    $t('ts.keyGenerated'));
  const saveKey = () => act('save-key',
    () => apiPost('/api/tailscale/key', { password, key: keyText }, 'PUT'),
    $t('ts.keySaved'));
  const removeKey = () => act('remove-key',
    () => apiPost('/api/tailscale/key', { password }, 'DELETE'),
    $t('ts.keyRemoved'));

  async function saveHost(host) {
    const draft = drafts[host.id];
    if (!validSshUser(draft.user) || !validSshPort(draft.port)) {
      error = $t('ts.invalidSsh');
      return;
    }
    await act(`host-${host.id}`,
      () => apiPost(`/api/tailscale/hosts/${encodeURIComponent(host.id)}/ssh`,
        { user: draft.user.trim(), port: Number(draft.port) }, 'PUT'),
      $t('ts.hostSaved'));
  }

  async function copyPublic() {
    try {
      await navigator.clipboard.writeText(data.key.public_key);
      info = $t('common.copied');
    } catch {
      error = $t('ts.copyFailed');
    }
  }

  function cleanUp() {
    observer?.disconnect();
    if (socket) { socket.onclose = null; socket.onmessage = null; socket.close(); }
    term?.dispose();
    observer = null; socket = null; term = null;
  }
  onDestroy(cleanUp);

  function finish(text, failed = false) {
    cleanUp();
    phase = 'closed';
    if (failed) error = text; else info = text;
    load();
  }

  const send = (payload) => socket?.readyState === WebSocket.OPEN && socket.send(JSON.stringify(payload));

  async function start() {
    const [{ Terminal }, { FitAddon }] = await Promise.all([
      import('@xterm/xterm'), import('@xterm/addon-fit'),
    ]);
    if (!socket) return;
    phase = 'open';
    await tick();
    term = new Terminal({ fontSize: 13, cursorBlink: true, scrollback: 5000, theme: { background: '#0b0d11', foreground: '#e5e7eb' } });
    const fit = new FitAddon();
    term.loadAddon(fit);
    term.open(screen);
    fit.fit();
    term.onData((input) => send({ type: 'input', data: input }));
    term.onResize(({ cols, rows }) => send({ type: 'resize', cols, rows }));
    observer = new ResizeObserver(() => fit.fit());
    observer.observe(screen);
    send({ type: 'resize', cols: term.cols, rows: term.rows });
    term.focus();
  }

  function open(host) {
    selected = host;
    error = ''; info = '';
    phase = 'opening';
    const secret = password;
    password = '';
    const queued = [];
    let ready = false;
    socket = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws/tailscale-terminal/${encodeURIComponent(host.id)}`);
    socket.onopen = () => socket.send(JSON.stringify({ password: secret, cols: 100, rows: 30 }));
    socket.onmessage = async ({ data: payload }) => {
      if (!ready) {
        let first;
        try { first = JSON.parse(payload); } catch { finish($t('ts.refused'), true); return; }
        if (first.error) { finish(first.error, true); return; }
        ready = true;
        try { await start(); } catch { finish($t('ts.loadFailed'), true); return; }
        queued.splice(0).forEach((chunk) => term?.write(chunk));
      } else if (term) term.write(payload);
      else queued.push(payload);
    };
    socket.onclose = ({ reason }) => finish(
      ready ? `${$t('ts.closed')}${reason ? `: ${reason}` : ''}` : $t('ts.refused'), !ready);
  }

  onMount(load);
</script>

<div class="panel vl-glass">
  <div class="panel-head">
    <h3><SquareTerminal size={16} /> {$t('ts.title')}</h3>
    <button class="vl-btn vl-btn-sm" on:click={load} disabled={loading}><RefreshCw size={14} /> {$t('common.refresh')}</button>
  </div>
  <p class="muted">{$t('ts.help')}</p>

  {#if loading && !data}
    <Loading text={$t('ts.loading')} />
  {:else if data}
    {#if error}<p class="msg-error" role="alert">{isRawNotFound(error) ? $t('rd.hosts.unavailable') : error}</p>{/if}
    {#if info}<p class="muted" role="status">{info}</p>{/if}
    {#if !data.available}
      <p class="msg-warn" role="status">{data.message}</p>
    {/if}

    <section aria-labelledby="ts-key-title">
      <h4 id="ts-key-title"><KeyRound size={15} /> {$t('ts.keyTitle')}</h4>
      {#if data.key.configured}
        <p class="muted">{$t('ts.keyReady')} <code>{data.key.fingerprint}</code></p>
        <label>{$t('ts.publicKey')}
          <textarea class="vl-input mono" readonly rows="2" value={data.key.public_key}></textarea>
        </label>
        <p class="muted">{$t('ts.publicKeyHelp')}</p>
        <div class="row">
          <button class="vl-btn vl-btn-sm" on:click={copyPublic}><Copy size={14} /> {$t('common.copy')}</button>
        </div>
      {:else}
        <p class="muted">{$t('ts.keyMissing')}</p>
      {/if}
      <div class="grid">
        <label>{$t('ts.panelPassword')}
          <input class="vl-input" type="password" autocomplete="current-password" bind:value={password} />
        </label>
        {#if !data.key.configured}
          <label>{$t('ts.importKey')}
            <textarea class="vl-input mono" rows="3" bind:value={keyText} autocomplete="off" spellcheck="false"></textarea>
          </label>
        {/if}
      </div>
      <div class="row">
        {#if !data.key.configured}
          <button class="vl-btn" disabled={!password || !!busy} on:click={generate}>{$t('ts.generateKey')}</button>
          <button class="vl-btn" disabled={!password || !keyText.trim() || !!busy} on:click={saveKey}>{$t('ts.saveKey')}</button>
        {:else}
          <button class="vl-btn danger" disabled={!password || !!busy} on:click={removeKey}><Trash2 size={14} /> {$t('ts.removeKey')}</button>
        {/if}
      </div>
    </section>

    <section aria-labelledby="ts-hosts-title">
      <h4 id="ts-hosts-title">{$t('ts.hosts')}</h4>
      {#if !data.hosts.length}
        <p class="muted">{$t('ts.noHosts')}</p>
      {:else}
        <ul class="hosts">
          {#each data.hosts as host (host.id)}
            <li>
              <div class="host-line">
                <span class:online={host.online} class="dot" aria-hidden="true"></span>
                <span class="host-name"><strong>{host.name}</strong>
                  <small>{hostAddress(host)}{host.os ? ` · ${host.os}` : ''}{host.self ? ` · ${$t('ts.thisHost')}` : ''} · {host.online ? $t('ts.online') : $t('ts.offline')}</small>
                </span>
              </div>
              <form class="row" on:submit|preventDefault={() => saveHost(host)}>
                <label>{$t('ts.sshUser')}
                  <input class="vl-input" bind:value={drafts[host.id].user} autocomplete="off" autocapitalize="none" spellcheck="false" maxlength="32" />
                </label>
                <label>{$t('ts.sshPort')}
                  <input class="vl-input port" type="number" min="1" max="65535" bind:value={drafts[host.id].port} />
                </label>
                <button class="vl-btn vl-btn-sm" type="submit" disabled={!!busy}>{$t('common.save')}</button>
                <button class="vl-btn vl-btn-sm vl-btn-primary" type="button"
                  disabled={!password || !canOpenTerminal(host, data.key) || phase !== 'closed'}
                  on:click={() => open(host)}>
                  <SquareTerminal size={14} /> {$t('ts.open')}
                </button>
              </form>
            </li>
          {/each}
        </ul>
        <p class="muted">{$t('ts.openHelp')}</p>
      {/if}
    </section>

    {#if phase !== 'closed'}
      <section aria-label={$t('ts.title')}>
        <div class="row between">
          <strong>{selected?.name}</strong>
          <button class="vl-btn vl-btn-sm" on:click={() => finish($t('ts.closed'))}>{$t('ts.close')}</button>
        </div>
        {#if phase === 'opening'}<Loading text={$t('ts.opening')} />{/if}
        <!-- Esc é do terminal (vim, por exemplo): não fecha a tela. -->
        <!-- svelte-ignore a11y-no-static-element-interactions -->
        <div class="screen" bind:this={screen} on:keydown={(e) => e.key === 'Escape' && e.preventDefault()}></div>
      </section>
    {/if}

    {#if sessions.active.length || sessions.recent.length}
      <section aria-labelledby="ts-sessions-title">
        <h4 id="ts-sessions-title">{$t('ts.sessions')}</h4>
        <ul class="sessions">
          {#each sessions.active as session (session.id)}
            <li><span class="dot online"></span> {session.host_name} · {session.username} · {$t('ts.active')}</li>
          {/each}
          {#each sessions.recent as session (session.id)}
            <li>{session.host_name} · {session.username} · {session.reason ?? ''}</li>
          {/each}
        </ul>
        <p class="muted">{$t('ts.sessionsHelp')}</p>
      </section>
    {/if}
  {/if}
</div>

<style>
  .panel { padding: 18px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; gap: 14px; }
  .panel-head, .row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
  .panel-head, .between { justify-content: space-between; }
  h3, h4 { margin: 0; display: flex; align-items: center; gap: 7px; }
  h3 { font-size: 15px; }
  h4 { font-size: 14px; margin-bottom: 8px; }
  section { display: flex; flex-direction: column; gap: 10px; }
  .muted { font-size: 13px; color: var(--vl-text-muted); margin: 0; overflow-wrap: anywhere; }
  .msg-error { color: var(--vl-red, #c00); margin: 0; overflow-wrap: anywhere; }
  .msg-warn { color: var(--vl-amber, #b45309); margin: 0; overflow-wrap: anywhere; }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(280px, 100%), 1fr)); gap: 10px; }
  label { display: flex; flex-direction: column; gap: 5px; font-size: 13px; color: var(--vl-text-muted); }
  .mono { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; }
  .hosts, .sessions { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 12px; }
  .hosts li { display: flex; flex-direction: column; gap: 8px; padding: 10px; border: 1px solid var(--vl-border, rgba(127,127,127,.25)); border-radius: 10px; }
  .host-line { display: flex; gap: 8px; align-items: center; min-width: 0; }
  .host-name { display: flex; flex-direction: column; min-width: 0; overflow-wrap: anywhere; }
  .host-name small { color: var(--vl-text-muted); }
  .dot { width: 9px; height: 9px; border-radius: 50%; background: var(--vl-text-muted); flex: none; display: inline-block; }
  .dot.online { background: var(--vl-green, #16a34a); }
  .port { width: 96px; }
  .danger { color: var(--vl-red, #c00); }
  .screen { min-height: 320px; padding: 10px; border-radius: 10px; background: #0b0d11; overflow: hidden; }
  button { min-height: 44px; }
  @media (max-width: 640px) {
    .screen { min-height: 260px; }
    .row > label { flex: 1 1 140px; }
  }
</style>
