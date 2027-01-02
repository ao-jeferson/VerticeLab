<script>
  // Terminal de um container. Pede a senha a cada abertura; o servidor confere e registra quem abriu.
  import { onDestroy, tick } from 'svelte';
  import '@xterm/xterm/css/xterm.css';
  import Loading from '../Loading.svelte';
  import { get } from 'svelte/store';
  import { t } from '../../lib/i18n.js';
  export let app;

  let name = (app.containers.find((c) => c.name === app.main.name && c.status === 'running') ?? app.containers.find((c) => c.status === 'running') ?? app.main).name;
  let password = '';
  let phase = 'closed'; // closed | opening | open
  let msg = '';
  let failed = false;
  let screen;
  let socket = null;
  let term = null;
  let observer = null;

  $: running = app.containers.filter((c) => c.status === 'running');

  function cleanUp() {
    observer?.disconnect();
    if (socket) { socket.onclose = null; socket.onmessage = null; socket.close(); }
    term?.dispose();
    observer = null; socket = null; term = null;
  }
  onDestroy(cleanUp);

  function finish(text, error) {
    cleanUp();
    phase = 'closed'; msg = text; failed = error;
  }

  const send = (data) => socket?.readyState === WebSocket.OPEN && socket.send(JSON.stringify(data));

  async function start() {
    // O xterm só é baixado quando alguém abre um terminal.
    const [{ Terminal }, { FitAddon }] = await Promise.all([import('@xterm/xterm'), import('@xterm/addon-fit')]);
    if (!socket) return;
    phase = 'open';
    await tick();
    term = new Terminal({ fontSize: 13, cursorBlink: true, scrollback: 5000, theme: { background: '#0b0d11', foreground: '#e5e7eb' } });
    const fit = new FitAddon();
    term.loadAddon(fit);
    term.open(screen);
    // Ajusta antes do foco: com o tamanho padrão, o navegador rolaria o painel até o cursor.
    fit.fit();
    term.onData((data) => send({ type: 'input', data }));
    term.onResize(({ cols, rows }) => send({ type: 'resize', cols, rows }));
    observer = new ResizeObserver(() => fit.fit());
    observer.observe(screen);
    send({ type: 'resize', cols: term.cols, rows: term.rows });
    term.focus();
  }

  function open() {
    const secret = password;
    password = ''; msg = ''; phase = 'opening';
    const queued = [];
    let ready = false;
    socket = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws/terminal/${encodeURIComponent(name)}`);
    socket.onopen = () => socket.send(JSON.stringify({ password: secret }));
    socket.onmessage = async ({ data }) => {
      if (!ready) {
        const first = JSON.parse(data);
        if (first.error) { finish(first.error, true); return; }
        ready = true;
        try { await start(); } catch { finish(get(t)('ap.term.loadError'), true); return; }
        queued.splice(0).forEach((d) => term?.write(d));
      } else if (term) term.write(data);
      else queued.push(data);
    };
    socket.onclose = ({ reason }) => finish(ready ? (reason && reason !== 'fechado' ? get(t)('ap.term.endedReason').replace('{reason}', reason) : get(t)('ap.term.ended')) : get(t)('ap.term.refused'), !ready);
  }
</script>

<div class="terminal">
  {#if phase === 'open'}
    <div class="session"><span><span class="vl-dot vl-dot-green"></span> {name}</span><button type="button" class="vl-btn vl-btn-sm" on:click={() => finish($t('ap.term.ended'), false)}>{$t('ap.term.end')}</button></div>
    <!-- Esc é do terminal (vim, por exemplo): não fecha o painel. -->
    <!-- svelte-ignore a11y-no-static-element-interactions -->
    <div class="screen" bind:this={screen} on:keydown={(e) => e.key === 'Escape' && e.preventDefault()}></div>
  {:else if !running.length}
    <p>{$t('ap.term.noneRunning')}</p>
  {:else}
    <form on:submit|preventDefault={open}>
      <p>{$t('ap.term.warning')}</p>
      {#if app.containers.length > 1}
        <label>{$t('ap.common.container')}
          <select class="vl-select" bind:value={name}>{#each running as c}<option value={c.name}>{c.name}</option>{/each}</select>
        </label>
      {/if}
      <label>{$t('ap.term.yourPassword')}
        <input class="vl-input" type="password" autocomplete="current-password" bind:value={password} />
      </label>
      {#if msg}<p class:failed role={failed ? 'alert' : 'status'}>{msg}</p>{/if}
      <button class="vl-btn vl-btn-primary" disabled={!password || phase === 'opening'}>{#if phase === 'opening'}<Loading inline text={$t('ap.term.opening')} />{:else}{$t('ap.term.open')}{/if}</button>
    </form>
  {/if}
</div>

<style>
  .terminal { display: flex; flex-direction: column; gap: 10px; height: 100%; min-height: 240px; }
  .session { flex: none; display: flex; align-items: center; justify-content: space-between; font-size: 13px; }
  .screen { flex: 1 1 0; min-height: 0; padding: 10px; border-radius: 10px; background: #0b0d11; overflow: hidden; }
  form { display: flex; flex-direction: column; align-items: flex-start; gap: 14px; }
  label { display: flex; flex-direction: column; gap: 6px; width: min(320px, 100%); font-size: 13px; color: var(--vl-text-muted); }
  p { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  p.failed { color: var(--vl-red); }
</style>
