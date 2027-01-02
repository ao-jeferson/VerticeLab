<script>
  import { t, locale } from '../../../lib/i18n.js';
  import { onMount } from 'svelte';
  import { KeyRound, Save, RotateCw, Undo2, Redo2 } from 'lucide-svelte';
  import { api, apiPost } from '../../../lib/api.js';
  import Loading from '../../../components/Loading.svelte';
  import { matchesText } from '../../../lib/search.js';

  export let onError = () => {};
  export let onInfo = () => {};

  let items = [];
  let drafts = {};
  let containers = [];
  let target = '';
  let password = '';
  let history = { versions: [], can_back: false, can_forward: false };
  // Comparação entre duas versões: por padrão, a atual contra a anterior.
  let compareFrom = '', compareTo = '', diff = null, comparing = false;
  // busy: chave em gravação, ou true nas outras ações.
  let busy = false, loading = true;
  let query = '';
  $: shown = items.filter((i) => matchesText(i.key, query));

  async function load() {
    try {
      const r = await api('/api/env');
      items = r.items || [];
      drafts = Object.fromEntries(items.map((i) => [i.key, i.secret ? '' : i.value]));
      history = await api('/api/env/history');
      compareTo = history.versions[0]?.id || '';
      compareFrom = history.versions[1]?.id || '';
      diff = null;
      const c = await api('/api/containers');
      containers = (Array.isArray(c) ? c : c.containers || []).filter((x) => x.name);
      if (!target && containers.length) target = containers[0].name;
    } catch (e) { onError(e.message); }
    finally { loading = false; }
  }

  // Um formulário, um Salvar: só grava o que mudou. Segredo em branco mantém o atual.
  $: changed = items.filter((i) => i.secret ? (drafts[i.key] ?? '') !== '' : (drafts[i.key] ?? '') !== (i.value ?? ''));
  async function saveAll() {
    busy = 'all';
    try {
      for (const item of changed) {
        await apiPost(`/api/env/${encodeURIComponent(item.key)}`, { value: drafts[item.key] ?? '' }, 'PUT');
      }
      onInfo(changed.length === 1 ? $t('cfg.env.savedOne') : $t('cfg.env.savedMany').replace('{count}', changed.length));
      await load();
    } catch (e) { onError(e.message); }
    finally { busy = false; }
  }

  async function move(direction) {
    busy = true;
    try {
      const r = await apiPost(`/api/env/history/${direction}`, {});
      onInfo(r.message);
      await load();
    } catch (e) { onError(e.message); }
    finally { busy = false; }
  }

  async function compare() {
    if (!compareFrom || !compareTo) { onError($t('env.chooseTwo')); return; }
    comparing = true;
    try {
      const r = await api(`/api/env/history/compare?a=${encodeURIComponent(compareFrom)}&b=${encodeURIComponent(compareTo)}`);
      diff = r.items;
    } catch (e) { onError(e.message); }
    finally { comparing = false; }
  }

  const whenText = (value) => {
    const d = new Date(value);
    return Number.isNaN(d.getTime()) ? value.replace('T', ' ').slice(0, 16) : d.toLocaleString($locale, { dateStyle: 'short', timeStyle: 'short' });
  };

  function shown(value) {
    return value === null ? $t('cfg.env.absent') : value === '' ? $t('cfg.env.empty') : value;
  }

  async function restart() {
    busy = true;
    try {
      const r = await apiPost(`/api/containers/${encodeURIComponent(target)}/action?action=restart`, {});
      onInfo(r.message);
    } catch (e) { onError(e.message); }
    finally { busy = false; }
  }

  async function cleanup() {
    if (!password) { onError($t('env.typePassword')); return; }
    busy = true;
    try {
      const r = await apiPost('/api/env/recreate', { container: target, password });
      password = '';
      onInfo(r.message);
    } catch (e) { onError(e.message); }
    finally { busy = false; }
  }

  onMount(load);
</script>

<div class="panel vl-glass env-panel">
  <div class="panel-head"><h3><KeyRound size={16} /> {$t('env.title')}</h3></div>
  <p class="muted">{$t('cfg.env.help')}</p>

  {#if loading}<Loading text={$t('env.loading')} />{/if}
  <label class="search"><input class="vl-input" type="search" placeholder={$t('cfg.env.search')} bind:value={query} aria-label={$t('cfg.env.search')} /></label>
  <form on:submit|preventDefault={saveAll}>
    {#each [[$t('cfg.env.commonSettings'), shown.filter((i) => !i.secret)], [$t('cfg.env.secrets'), shown.filter((i) => i.secret)]] as [title, group]}
      {#if group.length}
        <h4>{title}</h4>
        <div class="env-list">
          {#each group as item (item.key)}
            <div class="env-row">
              <label class="env-name" for={`env-${item.key}`}>{item.key}{#if item.secret}<span class="secret-state">{item.has_value ? $t('secret.configured') : $t('secret.notConfigured')}</span>{/if}</label>
              {#if item.secret}
                <input id={`env-${item.key}`} class="vl-input" type="password" autocomplete="new-password"
                  placeholder={item.has_value ? $t('cfg.env.savedKeep') : $t('cred.noValue')} bind:value={drafts[item.key]} />
              {:else}
                <input id={`env-${item.key}`} class="vl-input" type="text" autocomplete="off" bind:value={drafts[item.key]} />
              {/if}
            </div>
          {/each}
        </div>
      {/if}
    {/each}
    <div class="apply-row save-row">
      <button class="vl-btn vl-btn-primary" disabled={!!busy || !changed.length}>
        {#if busy === 'all'}<Loading inline />{:else}<Save size={14} />{/if}
        {$t('common.save')}{changed.length ? ` (${changed.length})` : ''}
      </button>
      <span class="muted">{$t(changed.length ? 'cfg.env.unsaved' : 'cfg.env.nothingChanged')}</span>
    </div>
  </form>

  <div class="history">
    <h4>{$t('env.history')}</h4>
    <p class="muted">{$t('env.historyHelp')}</p>
    <div class="apply-row">
      <button class="vl-btn vl-btn-sm" disabled={busy || !history.can_back} on:click={() => move('back')}><Undo2 size={14} /> {$t('common.back')}</button>
      <button class="vl-btn vl-btn-sm" disabled={busy || !history.can_forward} on:click={() => move('forward')}><Redo2 size={14} /> {$t('env.forward')}</button>
    </div>
    <ul class="versions">
      {#each history.versions as v (v.id)}
        <li class:current={v.current}>
          {whenText(v.at)} · {v.note} · {v.actor}{v.current ? $t('cfg.env.current') : ''}
        </li>
      {/each}
    </ul>
    {#if history.versions.length > 1}
      <h4>{$t('env.compare')}</h4>
      <div class="apply-row">
        <label class="muted" for="env-cmp-from">{$t('env.from')}</label>
        <select id="env-cmp-from" class="vl-input" bind:value={compareFrom}>
          {#each history.versions as v (v.id)}
            <option value={v.id}>{whenText(v.at)} · {v.note}</option>
          {/each}
        </select>
        <label class="muted" for="env-cmp-to">{$t('env.to')}</label>
        <select id="env-cmp-to" class="vl-input" bind:value={compareTo}>
          {#each history.versions as v (v.id)}
            <option value={v.id}>{whenText(v.at)} · {v.note}</option>
          {/each}
        </select>
        <button class="vl-btn vl-btn-sm" disabled={busy || comparing} on:click={compare}>
          {#if comparing}<Loading inline />{/if} {$t('cfg.env.compare')}
        </button>
      </div>
      {#if diff}
        {#if diff.length === 0}
          <p class="muted">{$t('env.noDiff')}</p>
        {:else}
          <ul class="diff">
            {#each diff as d (d.key)}
              <li>
                <code>{d.key}</code>: {shown(d.before)} → {shown(d.after)}{d.secret ? $t('cfg.env.secretHidden') : ''}
              </li>
            {/each}
          </ul>
        {/if}
      {/if}
    {/if}
  </div>

  <div class="apply">
    <h4><RotateCw size={14} /> {$t('env.service')}</h4>
    {#if busy === true}<p class="muted"><Loading inline text={$t('env.applying')} /></p>{/if}
    <div class="apply-row">
      <select class="vl-input" bind:value={target} aria-label={$t('env.service')}>
        {#each containers as c}<option value={c.name}>{c.name}</option>{/each}
      </select>
      <button class="vl-btn" disabled={busy || !target} on:click={restart}>{$t('env.restartContainer')}</button>
    </div>
    <p class="muted">{$t('env.restartHelp')}</p>
    <div class="apply-row">
      <input class="vl-input" type="password" placeholder={$t('env.yourPassword')} autocomplete="current-password" bind:value={password} aria-label={$t('env.adminPassword')} />
      <button class="vl-btn vl-btn-danger" disabled={busy || !target} on:click={cleanup}>{$t('env.restoreDefaults')}</button>
    </div>
  </div>
</div>

<style>
  .panel { padding: 18px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; gap: 12px; }
  .panel-head h3 { display: flex; align-items: center; gap: 8px; margin: 0; font-size: 15px; }
  .muted { color: var(--vl-text-muted); font-size: 13px; margin: 0; }
  .env-list { display: flex; flex-direction: column; gap: 8px; }
  .env-row { display: grid; grid-template-columns: minmax(110px, 220px) minmax(0, 1fr); gap: 8px; align-items: center; }
  .search .vl-input { width: 100%; }
  .save-row { margin-top: 12px; }
  .env-name { font-family: var(--vl-mono, monospace); font-size: 13px; display: flex; flex-direction: column; gap: 2px; }
  .secret-state { font-family: inherit; font-size: 12px; color: var(--vl-text-dim); }
  .apply { border-top: 1px solid var(--vl-border); padding-top: 12px; display: flex; flex-direction: column; gap: 8px; }
  .apply h4 { display: flex; align-items: center; gap: 6px; margin: 0; font-size: 14px; }
  .history { border-top: 1px solid var(--vl-border); padding-top: 12px; display: flex; flex-direction: column; gap: 8px; }
  .history h4 { margin: 0; font-size: 14px; }
  .versions { margin: 0; padding-left: 18px; font-size: 13px; color: var(--vl-text-muted); }
  .versions .current { color: var(--vl-text); font-weight: 600; }
  .diff { margin: 0; padding-left: 18px; font-size: 13px; display: flex; flex-direction: column; gap: 4px; overflow-wrap: anywhere; }
  .apply-row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
  @media (max-width: 640px) {
    .env-row { grid-template-columns: 1fr; }
  }
  /* No celular e na prévia do celular, onde a largura da janela não serve de medida. */
  :global(.mobile-shell) .env-row { grid-template-columns: minmax(0, 1fr); }
  :global(.mobile-shell) .env-name { overflow-wrap: anywhere; }
</style>
