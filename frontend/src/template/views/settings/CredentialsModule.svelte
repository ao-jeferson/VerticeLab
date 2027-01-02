<script>
  import { t, locale } from '../../../lib/i18n.js';
  import { onMount } from 'svelte';
  import { KeyRound, Eye, EyeOff, Save, Trash2, Plus } from 'lucide-svelte';
  import { api, apiPost } from '../../../lib/api.js';
  import Loading from '../../../components/Loading.svelte';

  export let onError = () => {};
  export let onInfo = () => {};

  let items = [];
  let loading = true;
  let busy = '';
  // Valor revelado (só enquanto a linha estiver aberta) e a senha digitada para revelar.
  let revealed = {};
  let passwords = {};
  let edits = {};
  let newName = '', newLabel = '', newValue = '';

  async function load() {
    try {
      items = (await api('/api/credentials')).items || [];
    } catch (e) { onError(e.message); }
    finally { loading = false; }
  }

  async function reveal(item) {
    if (!passwords[item.name]) { onError($t('cred.typePassword')); return; }
    busy = `${item.name}:ver`;
    try {
      const r = await apiPost(`/api/credentials/${encodeURIComponent(item.name)}/reveal`, { password: passwords[item.name] });
      revealed = { ...revealed, [item.name]: r.value };
      passwords = { ...passwords, [item.name]: '' };
    } catch (e) { onError(e.message); }
    finally { busy = ''; }
  }

  function hide(name) {
    const { [name]: _, ...rest } = revealed;
    revealed = rest;
  }

  async function save(item, value) {
    busy = `${item.name}:salvar`;
    try {
      const r = await apiPost(`/api/credentials/${encodeURIComponent(item.name)}`, { value }, 'PUT');
      onInfo(value ? $t('cfg.cred.changed').replace('{label}', item.label) : $t('cfg.cred.cleared').replace('{label}', item.label));
      hide(item.name);
      edits = { ...edits, [item.name]: '' };
      await load();
    } catch (e) { onError(e.message); }
    finally { busy = ''; }
  }

  async function remove(item) {
    if (!confirm($t('cfg.cred.deleteConfirm').replace('{delete}', $t('cred.delete')).replace('{label}', item.label))) return;
    busy = `${item.name}:apagar`;
    try {
      await apiPost(`/api/credentials/${encodeURIComponent(item.name)}`, {}, 'DELETE');
      onInfo($t('cfg.cred.deleted').replace('{label}', item.label));
      await load();
    } catch (e) { onError(e.message); }
    finally { busy = ''; }
  }

  async function add() {
    if (!newName.trim() || !newValue.trim()) { onError($t('cred.needNameValue')); return; }
    busy = 'nova';
    try {
      await apiPost(`/api/credentials/${encodeURIComponent(newName.trim())}`, { value: newValue, label: newLabel }, 'PUT');
      onInfo($t('cred.saved'));
      newName = ''; newLabel = ''; newValue = '';
      await load();
    } catch (e) { onError(e.message); }
    finally { busy = ''; }
  }

  function when(item) {
    if (!item.updated_at) return $t('cred.noChanges');
    const d = new Date(item.updated_at);
    const whenText = Number.isNaN(d.getTime()) ? item.updated_at.replace('T', ' ').slice(0, 16) : d.toLocaleString($locale, { dateStyle: 'short', timeStyle: 'short' });
    return $t('cfg.cred.changedAt').replace('{when}', whenText).replace('{by}', item.updated_by || '—');
  }

  onMount(load);
</script>

<div class="panel vl-glass cred-panel">
  <div class="panel-head"><h3><KeyRound size={16} /> {$t('cred.title')}</h3></div>
  <p class="muted">{$t('cred.help')}</p>

  {#if loading}<Loading text={$t('cred.loading')} />{/if}

  {#each items as item (item.name)}
    <div class="cred-row">
      <div class="cred-head">
        <strong>{item.label}</strong>
        <span class="muted">{item.has_value ? $t('cred.savedTag') : $t('cred.noValue')}{item.custom ? $t('cfg.cred.createdByPanel') : ''}</span>
      </div>
      {#if item.hint}<p class="muted">{item.hint}</p>{/if}
      <p class="muted small">{when(item)}</p>

      {#if revealed[item.name] !== undefined}
        <div class="apply-row">
          <input class="vl-input" type="text" readonly value={revealed[item.name]} aria-label={$t('cfg.cred.valueOf').replace('{value}', $t('cred.value')).replace('{label}', item.label)} />
          <button class="vl-btn vl-btn-sm" on:click={() => hide(item.name)}><EyeOff size={14} /> {$t('cred.hide')}</button>
        </div>
      {:else if item.has_value}
        <div class="apply-row">
          <input class="vl-input" type="password" autocomplete="current-password" placeholder=${$t('cred.yourPassword')} bind:value={passwords[item.name]} aria-label={$t('cfg.cred.passwordToSee').replace('{label}', item.label)} />
          <button class="vl-btn vl-btn-sm" disabled={!!busy} on:click={() => reveal(item)}><Eye size={14} /> {$t('cred.showValue')}</button>
        </div>
      {/if}

      <div class="apply-row">
        <input class="vl-input" type="password" autocomplete="new-password" placeholder=${$t('cred.newValue')} bind:value={edits[item.name]} aria-label={$t('cfg.cred.newValueOf').replace('{label}', item.label)} />
        <button class="vl-btn vl-btn-sm" disabled={!!busy} on:click={() => save(item, (edits[item.name] ?? '').trim())}>
          {#if busy === `${item.name}:salvar`}<Loading inline />{:else}<Save size={14} />{/if} {$t('common.save')}
        </button>
        {#if item.custom}
          <button class="vl-btn vl-btn-sm" disabled={!!busy} on:click={() => remove(item)}><Trash2 size={14} /> {$t('cred.delete')}</button>
        {/if}
      </div>
    </div>
  {/each}

  <div class="cred-row">
    <h4><Plus size={14} /> {$t('cred.new')}</h4>
    <div class="apply-row">
      <input class="vl-input" type="text" autocomplete="off" placeholder={$t('cfg.cred.namePlaceholder')} bind:value={newName} aria-label={$t('cred.nameLabel')} />
      <input class="vl-input" type="text" autocomplete="off" placeholder={$t('cred.labelOpt')} bind:value={newLabel} aria-label={$t('cred.labelField')} />
    </div>
    <div class="apply-row">
      <input class="vl-input" type="password" autocomplete="new-password" placeholder={$t('cred.value')} bind:value={newValue} aria-label={$t('cred.valueField')} />
      <button class="vl-btn vl-btn-primary vl-btn-sm" disabled={!!busy} on:click={add}>{$t('common.add')}</button>
    </div>
  </div>
</div>

<style>
  .panel { padding: 18px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; gap: 12px; }
  .panel-head h3 { display: flex; align-items: center; gap: 8px; margin: 0; font-size: 15px; }
  .muted { color: var(--vl-text-muted); font-size: 13px; margin: 0; }
  .small { font-size: 12px; }
  .cred-row { display: flex; flex-direction: column; gap: 8px; padding-top: 10px; border-top: 1px solid var(--vl-border, rgba(127,127,127,.25)); }
  .cred-row h4 { display: flex; align-items: center; gap: 6px; margin: 0; font-size: 13px; }
  .cred-head { display: flex; gap: 10px; align-items: baseline; flex-wrap: wrap; }
  .apply-row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
  .apply-row .vl-input { flex: 1 1 220px; min-width: 0; }
</style>
