<script>
  import { ListTree, ScrollText } from 'lucide-svelte';
  import { t } from '../../../lib/i18n.js';
  import { api, apiPost } from '../../../lib/api.js';
  import Loading from '../../../components/Loading.svelte';
  import PasswordDialog from '../../../components/PasswordDialog.svelte';

  export let onDone = () => {};

  let open = false, services = null, failed = false;
  let unit = '', errorsOnly = false, lines = null, logError = '', reading = false;
  let asking = '', busy = false, error = '', message = '';

  async function load() {
    failed = false;
    try { services = (await api('/api/host/services')).services; } catch { failed = true; }
  }

  async function readLogs() {
    reading = true; logError = '';
    const query = new URLSearchParams({ service: unit, errors: errorsOnly });
    try { lines = (await api(`/api/host/logs?${query}`)).lines; }
    catch { lines = null; logError = $t('cfg.sys.logReadError'); }
    finally { reading = false; }
  }

  function showLogs(name) { unit = name; readLogs(); }

  async function restart(password) {
    busy = true; error = '';
    try {
      message = (await apiPost('/api/host/services/restart', { service: asking, password })).message;
      asking = '';
      await load();
      onDone();
    } catch (e) { error = e.message; }
    finally { busy = false; }
  }

  // Cada leitura cria um container auxiliar no servidor: só busca quando a pessoa abre.
  function toggle() {
    open = !open;
    if (open && !services) load();
  }
</script>

<div class="panel vl-glass">
  <div class="panel-head">
    <h3><ListTree size={16} /> {$t('cfg.sys.title')}</h3>
    <button class="vl-btn vl-btn-sm" aria-expanded={open} on:click={toggle}>{$t(open ? 'cfg.sys.close' : 'cfg.sys.open')}</button>
  </div>
  {#if open}
    {#if failed}
      <p class="msg-error" role="alert">{$t('cfg.sys.readError')}</p>
      <div><button class="vl-btn" on:click={load}>{$t('common.retry')}</button></div>
    {:else if !services}
      <Loading inline text={$t('cfg.sys.reading')} />
    {:else}
      {#if message}<p class="msg-ok" role="status">{message}</p>{/if}
      <ul>
        {#each services as s (s.name)}
          <li>
            <span class="service"><strong>{s.name.replace(/\.service$/, '')}</strong><span class="muted">{s.description}</span></span>
            <span class="row">
              {#if s.state === 'failed'}<span class="vl-badge vl-badge-red">{$t('cfg.sys.failed')}</span>{/if}
              <button class="vl-btn vl-btn-sm" on:click={() => showLogs(s.name)}>{$t('cfg.sys.logs')}</button>
              <button class="vl-btn vl-btn-sm" disabled={!s.restartable} title={s.restartable ? undefined : $t('cfg.sys.noRestart')}
                on:click={() => { asking = s.name; error = ''; message = ''; }}>{$t('cfg.sys.restart')}</button>
            </span>
          </li>
        {/each}
      </ul>

      <div class="row">
        <select class="vl-input grow" bind:value={unit} aria-label={$t('cfg.sys.logSource')}>
          <option value="">{$t('cfg.sys.wholeSystem')}</option>
          {#each services as s (s.name)}<option value={s.name}>{s.name}</option>{/each}
        </select>
        <label class="check"><input type="checkbox" bind:checked={errorsOnly} /> {$t('cfg.sys.errorsOnly')}</label>
        <button class="vl-btn" disabled={reading} on:click={readLogs}>{#if reading}<Loading inline />{:else}<ScrollText size={14} />{/if} {$t('cfg.sys.readLogs')}</button>
      </div>
      {#if logError}<p class="msg-error" role="alert">{logError}</p>{/if}
      {#if lines}
        {#if lines.length}<pre>{lines.join('\n')}</pre>{:else}<p class="muted">{$t('cfg.sys.noLines')}</p>{/if}
      {/if}
    {/if}
  {/if}
</div>

{#if asking}
  <PasswordDialog title={$t('cfg.sys.restartName').replace('{name}', asking.replace(/\.service$/, ''))} text={$t('cfg.sys.restartText')}
    button={$t('cfg.sys.restartService')} {busy} {error} onConfirm={restart} onCancel={() => (asking = '')} />
{/if}

<style>
  .panel { padding: 18px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; gap: 12px; }
  .panel-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
  .panel-head h3 { margin: 0; display: flex; align-items: center; gap: 8px; font-size: 15px; }
  p { margin: 0; font-size: 14px; }
  .muted { font-size: 13px; color: var(--vl-text-muted); }
  .msg-error { color: var(--vl-red); }
  .msg-ok { color: var(--vl-green); }
  .row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
  .grow { flex: 1; min-width: 180px; }
  .check { display: flex; align-items: center; gap: 6px; font-size: 13px; }
  ul { list-style: none; margin: 0; padding: 0; max-height: 320px; overflow-y: auto; font-size: 14px; }
  li { display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 8px 6px 8px 0; border-bottom: 1px solid var(--vl-border); }
  .service { display: flex; flex-direction: column; gap: 2px; min-width: 0; overflow-wrap: anywhere; }
  pre { margin: 0; padding: 10px; max-height: 360px; overflow: auto; border: 1px solid var(--vl-border); border-radius: var(--vl-radius-sm); font-size: 12px; white-space: pre-wrap; overflow-wrap: anywhere; }
</style>
