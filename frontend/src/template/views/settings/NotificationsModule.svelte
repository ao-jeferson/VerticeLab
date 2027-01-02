<script>
  import { t } from '../../../lib/i18n.js';
  import { Bell, Send, Save } from 'lucide-svelte';
  import { api, apiPost } from '../../../lib/api.js';
  import { isAdmin } from '../../../lib/live.js';
  import Loading from '../../../components/Loading.svelte';

  export let onError = () => {};
  export let onInfo = () => {};

  let cfg = null, loading = false, busy = '';
  const NAMES = { ntfy: 'ntfy', telegram: 'Telegram', mqtt: 'MQTT', push: 'Push' };
  let nt = { enabled: false, server: 'https://ntfy.sh', topic: '', token: '', priority: 4, click_url: '' };
  let tg = { enabled: false, bot_token: '', chat_id: '', message_thread_id: '', silent: false };
  let mq = { enabled: false, host: '', port: 1883, topic: 'verticelab/alerts', username: '', password: '' };
  let pushSupported = typeof navigator !== 'undefined' && 'serviceWorker' in navigator && 'PushManager' in window;

  // Foto do que está salvo: Salvar só acende com mudança (segredo digitado conta).
  let saved = { ntfy: '', telegram: '', mqtt: '' };
  const snapshot = () => { saved = { ntfy: JSON.stringify(nt), telegram: JSON.stringify(tg), mqtt: JSON.stringify(mq) }; };
  $: dirty = {
    ntfy: !!cfg && JSON.stringify(nt) !== saved.ntfy,
    telegram: !!cfg && JSON.stringify(tg) !== saved.telegram,
    mqtt: !!cfg && JSON.stringify(mq) !== saved.mqtt,
  };

  async function load() {
    try {
      cfg = await api('/api/notifications/channels');
      nt = { ...nt, enabled: cfg.ntfy.enabled, server: cfg.ntfy.server, topic: cfg.ntfy.topic, priority: cfg.ntfy.priority ?? 4, click_url: cfg.ntfy.click_url ?? '' };
      tg = { ...tg, enabled: cfg.telegram.enabled, chat_id: cfg.telegram.chat_id, message_thread_id: cfg.telegram.message_thread_id ?? '', silent: !!cfg.telegram.silent };
      mq = { ...mq, enabled: cfg.mqtt.enabled, host: cfg.mqtt.host, port: cfg.mqtt.port, topic: cfg.mqtt.topic, username: cfg.mqtt.username };
      snapshot();
    } catch (e) { onError(e.message); }
    finally { loading = false; }
  }

  async function save(channel, body) {
    busy = `save:${channel}`;
    try {
      cfg = await apiPost(`/api/notifications/channels/${channel}`, body, 'PUT');
      // Segredo enviado não fica na tela: limpa o campo e volta ao estado salvo.
      if (channel === 'ntfy') nt = { ...nt, token: '' };
      if (channel === 'telegram') tg = { ...tg, bot_token: '' };
      if (channel === 'mqtt') mq = { ...mq, password: '' };
      snapshot();
      onInfo($t('cfg.notif.channelSaved').replace('{name}', NAMES[channel]));
    } catch (e) { onError(e.message); }
    finally { busy = ''; }
  }

  async function test(channel) {
    busy = channel;
    try {
      await apiPost(`/api/notifications/test/${channel}`, {});
      onInfo($t('cfg.notif.testSent').replace('{name}', NAMES[channel]));
    } catch (e) { onError(e.message); }
    finally { busy = ''; }
  }

  // Push: pede permissão no navegador, inscreve e manda a inscrição ao servidor.
  async function enablePush() {
    busy = 'save:push';
    try {
      const permission = await Notification.requestPermission();
      if (permission !== 'granted') throw new Error($t('notif.denied'));
      const reg = await navigator.serviceWorker.register('/sw.js');
      const { public_key } = await api('/api/notifications/push/key');
      const key = Uint8Array.from(atob(public_key.replace(/-/g, '+').replace(/_/g, '/')), (c) => c.charCodeAt(0));
      const sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key });
      await apiPost('/api/notifications/push/subscribe', sub.toJSON());
      onInfo($t('notif.pushOn'));
      if ($isAdmin) await load();
    } catch (e) { onError(e.message); }
    finally { busy = ''; }
  }

  // Usuário comum só ativa o push do próprio navegador: os canais são do administrador.
  $: if ($isAdmin && !cfg) { loading = true; load(); }
</script>

<div class="panel vl-glass wide">
  <div class="panel-head"><h3><Bell size={16} /> {$t('notif.channels')}</h3></div>
  <p class="muted">{$t('notif.channelsHelp')}</p>

  {#if loading}<Loading text={$t('notif.loading')} />{/if}
  <div class="channels">
    {#if $isAdmin}
    <section class="channel">
      <h4>ntfy</h4>
      <label class="check"><input type="checkbox" bind:checked={nt.enabled} /> {$t('notif.on')}</label>
      <label class="field">{$t('cfg.notif.server')}
        <input class="vl-input" type="url" bind:value={nt.server} placeholder="https://ntfy.sh" />
      </label>
      <label class="field">{$t('notif.topic')}
        <input class="vl-input" bind:value={nt.topic} placeholder={$t('notif.ntfyHint')} autocomplete="off" />
      </label>
      <label class="field"><span>{$t('cfg.notif.accessToken')} <span class="secret-state">{cfg?.ntfy.has_token ? $t('secret.configured') : $t('secret.notConfigured')}</span></span>
        <input class="vl-input" type="password" bind:value={nt.token} placeholder={cfg?.ntfy.has_token ? $t('secret.replaceHint') : $t('cfg.notif.tokenProtected')} autocomplete="off" />
      </label>
      <div class="pair">
        <label class="field">{$t('notif.priority')}
          <select class="vl-input" bind:value={nt.priority}>
            <option value={5}>5 — {$t('notif.priorityMax')}</option>
            <option value={4}>4 — {$t('notif.priorityHigh')}</option>
            <option value={3}>3 — {$t('notif.priorityDefault')}</option>
            <option value={2}>2 — {$t('notif.priorityLow')}</option>
            <option value={1}>1 — {$t('notif.priorityMin')}</option>
          </select>
        </label>
        <label class="field">{$t('notif.clickUrl')}
          <input class="vl-input" type="url" bind:value={nt.click_url} placeholder="https://…" autocomplete="off" />
        </label>
      </div>
      <p class="muted">{$t('notif.ntfyWarn')}</p>
      <div class="actions">
        <button class="vl-btn vl-btn-sm" disabled={!!busy || !dirty.ntfy} on:click={() => save('ntfy', nt)}>{#if busy === 'save:ntfy'}<Loading inline />{:else}<Save size={14} />{/if} {$t('common.save')}</button>
        <button class="vl-btn vl-btn-sm" disabled={!!busy} on:click={() => test('ntfy')}>{#if busy === 'ntfy'}<Loading inline text={$t('common.sending')} />{:else}<Send size={14} /> {$t('cfg.notif.test')}{/if}</button>
      </div>
    </section>

    <section class="channel">
      <h4>Telegram</h4>
      <label class="check"><input type="checkbox" bind:checked={tg.enabled} /> {$t('notif.on')}</label>
      <label class="field"><span>{$t('cfg.notif.botToken')} <span class="secret-state">{cfg?.telegram.has_token ? $t('secret.configured') : $t('secret.notConfigured')}</span></span>
        <input class="vl-input" type="password" bind:value={tg.bot_token} placeholder={cfg?.telegram.has_token ? $t('secret.replaceHint') : $t('notif.botfather')} autocomplete="off" />
      </label>
      <label class="field">Chat ID
        <input class="vl-input" bind:value={tg.chat_id} placeholder={$t('notif.exChat')} />
      </label>
      <label class="field">{$t('notif.threadId')}
        <input class="vl-input" inputmode="numeric" bind:value={tg.message_thread_id} placeholder={$t('notif.threadHint')} autocomplete="off" />
      </label>
      <label class="check"><input type="checkbox" bind:checked={tg.silent} /> {$t('notif.silent')}</label>
      <div class="actions">
        <button class="vl-btn vl-btn-sm" disabled={!!busy || !dirty.telegram} on:click={() => save('telegram', tg)}>{#if busy === 'save:telegram'}<Loading inline />{:else}<Save size={14} />{/if} {$t('common.save')}</button>
        <button class="vl-btn vl-btn-sm" disabled={!!busy} on:click={() => test('telegram')}>{#if busy === 'telegram'}<Loading inline text={$t('common.sending')} />{:else}<Send size={14} /> {$t('cfg.notif.test')}{/if}</button>
      </div>
    </section>

    <section class="channel">
      <h4>MQTT</h4>
      <label class="check"><input type="checkbox" bind:checked={mq.enabled} /> {$t('notif.on')}</label>
      <label class="field">Broker
        <input class="vl-input" bind:value={mq.host} placeholder={$t('notif.exBroker')} />
      </label>
      <div class="pair">
        <label class="field">{$t('notif.port')} <input class="vl-input" type="number" bind:value={mq.port} /></label>
        <label class="field">{$t('notif.topic')} <input class="vl-input" bind:value={mq.topic} /></label>
      </div>
      <label class="field">{$t('notif.user')} <input class="vl-input" bind:value={mq.username} autocomplete="off" /></label>
      <label class="field"><span>{$t('cfg.notif.password')} <span class="secret-state">{cfg?.mqtt.has_password ? $t('secret.configured') : $t('secret.notConfigured')}</span></span>
        <input class="vl-input" type="password" bind:value={mq.password} placeholder={cfg?.mqtt.has_password ? $t('secret.replaceHint') : $t('common.optional')} autocomplete="new-password" />
      </label>
      <div class="actions">
        <button class="vl-btn vl-btn-sm" disabled={!!busy || !dirty.mqtt} on:click={() => save('mqtt', mq)}>{#if busy === 'save:mqtt'}<Loading inline />{:else}<Save size={14} />{/if} {$t('common.save')}</button>
        <button class="vl-btn vl-btn-sm" disabled={!!busy} on:click={() => test('mqtt')}>{#if busy === 'mqtt'}<Loading inline text={$t('common.sending')} />{:else}<Send size={14} /> {$t('cfg.notif.test')}{/if}</button>
      </div>
    </section>
    {/if}

    <section class="channel">
      <h4>{$t('notif.pushThis')}</h4>
      {#if pushSupported}
        <p class="muted">{cfg ? $t('cfg.notif.browsers').replace('{count}', cfg.push.subscriptions) : ''}</p>
        <div class="actions">
          <button class="vl-btn vl-btn-sm" disabled={!!busy} on:click={enablePush}>{#if busy === 'save:push'}<Loading inline />{:else}<Bell size={14} />{/if} {$t('cfg.notif.enablePush')}</button>
          {#if $isAdmin}<button class="vl-btn vl-btn-sm" disabled={!!busy} on:click={() => test('push')}>{#if busy === 'push'}<Loading inline text={$t('common.sending')} />{:else}<Send size={14} /> {$t('cfg.notif.test')}{/if}</button>{/if}
        </div>
      {:else}
        <p class="muted">{$t('notif.pushNo')}</p>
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
  .field { display: flex; flex-direction: column; gap: 6px; font-size: 13px; color: var(--vl-text-muted); }
  .check { display: flex; align-items: center; gap: 8px; font-size: 13px; }
  .pair { display: grid; grid-template-columns: 76px minmax(0, 1fr); gap: 8px; }
  .actions { display: flex; gap: 8px; flex-wrap: wrap; }
  .secret-state { color: var(--vl-text-dim); font-size: 12px; }
  /* No celular e na prévia do celular, onde a largura da janela não serve de medida. */
  :global(.mobile-shell) .channels { grid-template-columns: minmax(0, 1fr); }
</style>
