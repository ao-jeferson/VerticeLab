<script>
  import { Bell, Send, Save } from 'lucide-svelte';
  import { api, apiPost } from '../../../lib/api.js';
  import { isAdmin } from '../../../lib/live.js';
  import Loading from '../../../components/Loading.svelte';

  export let onError = () => {};
  export let onInfo = () => {};

  let cfg = null, loading = false, busy = '';
  const NAMES = { ntfy: 'ntfy', telegram: 'Telegram', mqtt: 'MQTT', push: 'Push' };
  let nt = { enabled: false, server: 'https://ntfy.sh', topic: '', token: '' };
  let tg = { enabled: false, bot_token: '', chat_id: '' };
  let mq = { enabled: false, host: '', port: 1883, topic: 'verticelab/alerts', username: '', password: '' };
  let pushSupported = typeof navigator !== 'undefined' && 'serviceWorker' in navigator && 'PushManager' in window;

  async function load() {
    try {
      cfg = await api('/api/notifications/channels');
      nt = { ...nt, enabled: cfg.ntfy.enabled, server: cfg.ntfy.server, topic: cfg.ntfy.topic };
      tg = { ...tg, enabled: cfg.telegram.enabled, chat_id: cfg.telegram.chat_id };
      mq = { ...mq, enabled: cfg.mqtt.enabled, host: cfg.mqtt.host, port: cfg.mqtt.port, topic: cfg.mqtt.topic, username: cfg.mqtt.username };
    } catch (e) { onError(e.message); }
    finally { loading = false; }
  }

  async function save(channel, body) {
    busy = `save:${channel}`;
    try {
      cfg = await apiPost(`/api/notifications/channels/${channel}`, body, 'PUT');
      onInfo(`Canal ${NAMES[channel]} salvo.`);
    } catch (e) { onError(e.message); }
    finally { busy = ''; }
  }

  async function test(channel) {
    busy = channel;
    try {
      await apiPost(`/api/notifications/test/${channel}`, {});
      onInfo(`Teste enviado pelo canal ${NAMES[channel]}.`);
    } catch (e) { onError(e.message); }
    finally { busy = ''; }
  }

  // Push: pede permissão no navegador, inscreve e manda a inscrição ao servidor.
  async function enablePush() {
    busy = 'save:push';
    try {
      const permission = await Notification.requestPermission();
      if (permission !== 'granted') throw new Error('Permissão de notificações negada no navegador.');
      const reg = await navigator.serviceWorker.register('/sw.js');
      const { public_key } = await api('/api/notifications/push/key');
      const key = Uint8Array.from(atob(public_key.replace(/-/g, '+').replace(/_/g, '/')), (c) => c.charCodeAt(0));
      const sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key });
      await apiPost('/api/notifications/push/subscribe', sub.toJSON());
      onInfo('Este navegador recebe notificações push.');
      if ($isAdmin) await load();
    } catch (e) { onError(e.message); }
    finally { busy = ''; }
  }

  // Usuário comum só ativa o push do próprio navegador: os canais são do administrador.
  $: if ($isAdmin && !cfg) { loading = true; load(); }
</script>

<div class="panel vl-glass wide">
  <div class="panel-head"><h3><Bell size={16} /> Canais de notificação</h3></div>
  <p class="muted">Os alertas do painel são enviados para os canais ligados. O teste usa o que já foi salvo.</p>

  {#if loading}<Loading text="Carregando canais…" />{/if}
  <div class="channels">
    {#if $isAdmin}
    <section class="channel">
      <h4>ntfy</h4>
      <label class="check"><input type="checkbox" bind:checked={nt.enabled} /> Ligado</label>
      <label class="field">Servidor
        <input class="vl-input" type="url" bind:value={nt.server} placeholder="https://ntfy.sh" />
      </label>
      <label class="field">Tópico
        <input class="vl-input" bind:value={nt.topic} placeholder="um nome difícil de adivinhar" autocomplete="off" />
      </label>
      <label class="field">Token de acesso
        <input class="vl-input" type="password" bind:value={nt.token} placeholder={cfg?.ntfy.has_token ? 'Já salvo. Deixe em branco para manter.' : 'só se o tópico for protegido'} autocomplete="off" />
      </label>
      <p class="muted">No ntfy.sh sem token, quem souber o tópico lê os avisos.</p>
      <div class="actions">
        <button class="vl-btn vl-btn-sm" disabled={!!busy} on:click={() => save('ntfy', nt)}>{#if busy === 'save:ntfy'}<Loading inline />{:else}<Save size={14} />{/if} Salvar</button>
        <button class="vl-btn vl-btn-sm" disabled={!!busy} on:click={() => test('ntfy')}>{#if busy === 'ntfy'}<Loading inline text="Enviando…" />{:else}<Send size={14} /> Testar{/if}</button>
      </div>
    </section>

    <section class="channel">
      <h4>Telegram</h4>
      <label class="check"><input type="checkbox" bind:checked={tg.enabled} /> Ligado</label>
      <label class="field">Token do bot
        <input class="vl-input" type="password" bind:value={tg.bot_token} placeholder={cfg?.telegram.has_token ? 'Já salvo. Deixe em branco para manter.' : 'Token do BotFather'} autocomplete="off" />
      </label>
      <label class="field">Chat ID
        <input class="vl-input" bind:value={tg.chat_id} placeholder="ex.: 123456789" />
      </label>
      <div class="actions">
        <button class="vl-btn vl-btn-sm" disabled={!!busy} on:click={() => save('telegram', tg)}>{#if busy === 'save:telegram'}<Loading inline />{:else}<Save size={14} />{/if} Salvar</button>
        <button class="vl-btn vl-btn-sm" disabled={!!busy} on:click={() => test('telegram')}>{#if busy === 'telegram'}<Loading inline text="Enviando…" />{:else}<Send size={14} /> Testar{/if}</button>
      </div>
    </section>

    <section class="channel">
      <h4>MQTT</h4>
      <label class="check"><input type="checkbox" bind:checked={mq.enabled} /> Ligado</label>
      <label class="field">Broker
        <input class="vl-input" bind:value={mq.host} placeholder="ex.: broker.local" />
      </label>
      <div class="pair">
        <label class="field">Porta <input class="vl-input" type="number" bind:value={mq.port} /></label>
        <label class="field">Tópico <input class="vl-input" bind:value={mq.topic} /></label>
      </div>
      <label class="field">Usuário <input class="vl-input" bind:value={mq.username} autocomplete="off" /></label>
      <label class="field">Senha
        <input class="vl-input" type="password" bind:value={mq.password} placeholder={cfg?.mqtt.has_password ? 'Já salva. Deixe em branco para manter.' : 'opcional'} autocomplete="new-password" />
      </label>
      <div class="actions">
        <button class="vl-btn vl-btn-sm" disabled={!!busy} on:click={() => save('mqtt', mq)}>{#if busy === 'save:mqtt'}<Loading inline />{:else}<Save size={14} />{/if} Salvar</button>
        <button class="vl-btn vl-btn-sm" disabled={!!busy} on:click={() => test('mqtt')}>{#if busy === 'mqtt'}<Loading inline text="Enviando…" />{:else}<Send size={14} /> Testar{/if}</button>
      </div>
    </section>
    {/if}

    <section class="channel">
      <h4>Push (este navegador)</h4>
      {#if pushSupported}
        <p class="muted">{cfg ? `${cfg.push.subscriptions} navegador(es) inscrito(s).` : ''}</p>
        <div class="actions">
          <button class="vl-btn vl-btn-sm" disabled={!!busy} on:click={enablePush}>{#if busy === 'save:push'}<Loading inline />{:else}<Bell size={14} />{/if} Ativar push neste navegador</button>
          {#if $isAdmin}<button class="vl-btn vl-btn-sm" disabled={!!busy} on:click={() => test('push')}>{#if busy === 'push'}<Loading inline text="Enviando…" />{:else}<Send size={14} /> Testar{/if}</button>{/if}
        </div>
      {:else}
        <p class="muted">Este navegador não oferece push. Use HTTPS ou localhost.</p>
      {/if}
    </section>
  </div>
</div>

<style>
  .panel { padding: 18px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; gap: 12px; }
  .wide { grid-column: 1 / -1; }
  .panel-head h3 { margin: 0; display: flex; align-items: center; gap: 8px; font-size: 15px; }
  .muted { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  .channels { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 200px), 1fr)); gap: 24px 20px; }
  .channel { display: flex; flex-direction: column; gap: 10px; }
  .channel h4 { margin: 0; font-size: 14px; }
  .field { display: flex; flex-direction: column; gap: 6px; font-size: 12.5px; color: var(--vl-text-muted); }
  .check { display: flex; align-items: center; gap: 8px; font-size: 13px; }
  .pair { display: grid; grid-template-columns: 76px minmax(0, 1fr); gap: 8px; }
  .actions { display: flex; gap: 8px; flex-wrap: wrap; }
  /* No celular e na prévia do celular, onde a largura da janela não serve de medida. */
  :global(.mobile-shell) .channels { grid-template-columns: minmax(0, 1fr); }
</style>
