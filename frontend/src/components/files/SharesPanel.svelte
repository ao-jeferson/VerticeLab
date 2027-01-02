<script>
  // Unidades, mounts do Docker e compartilhamentos (Samba local + disco WebDAV).
  import { onMount } from 'svelte';
  import { HardDrive, Network, Plus, Trash2 } from 'lucide-svelte';
  import { api, apiPost } from '../../lib/api.js';
  import { t } from '../../lib/i18n.js';
  import Collapsible from '../Collapsible.svelte';
  import { countBadge } from '../../lib/collapse.js';

  export let currentPath = '';
  export let onOpen = () => {};
  export let onRelease = () => {};

  let units = [], mounts = [], volumes = [], shares = [], samba = null;
  let error = '', info = '', busy = false, creating = false;
  let form = { name: '', path: '', kind: 'webdav', read_only: true, username: '', share_password: '', password: '' };

  async function load() {
    try {
      const [u, d, s] = await Promise.all([
        api('/api/files/units'), api('/api/files/docker-mounts'), api('/api/files/shares'),
      ]);
      units = u.units; mounts = d.mounts; volumes = d.volumes; shares = s.shares; samba = s.samba;
    } catch (e) { error = e.message; }
  }
  onMount(load);

  async function act(fn, message) {
    busy = true; error = ''; info = '';
    try { const r = await fn(); info = message(r); await load(); }
    catch (e) { error = e.message; }
    finally { busy = false; }
  }

  const create = () => act(
    () => apiPost('/api/files/shares', { ...form, path: form.path || currentPath }),
    (r) => `${r.kind === 'samba' ? 'Samba' : 'WebDAV'} ${r.name}: ${r.url}` +
      (r.generated_password ? ` · ${$t('fl.shareGenerated').replace('{password}', r.generated_password)}` : '') +
      (r.warning ? ` · ${r.warning}` : ''),
  ).then(() => { if (!error) creating = false; });

  const toggle = (share) => {
    const password = prompt($t('files.share.adminPassword'));
    if (!password) return;
    act(() => apiPost('/api/files/shares/toggle', { password, name: share.name, kind: share.kind, enabled: !share.enabled }),
      () => `${share.name}: ${share.enabled ? $t('files.share.off') : $t('files.share.on')}.`);
  };

  const revoke = (share) => {
    const password = prompt($t('files.share.adminPassword'));
    if (!password) return;
    act(() => apiPost('/api/files/shares/delete', { password, name: share.name, kind: share.kind }),
      () => $t('fl.shareRevoked').replace('{name}', share.name));
  };

  const gb = (v) => (v == null ? '—' : `${v} GB`);
</script>

<section class="panel vl-glass" aria-label={$t('files.units')}>
  <Collapsible id="arquivos-unidades" title={$t('files.units')} badge={countBadge(units.length)} forceOpen={!!error}>
    <HardDrive size={16} slot="icon" />
  <p class="muted">{$t('files.units.help')}</p>
  {#if error}<p class="vl-alert vl-alert-red" role="alert">{error}</p>{/if}
  {#if info}<p class="vl-alert vl-alert-green" role="status">{info}</p>{/if}
  <ul class="rows">
    {#each units as u (u.mount + u.device)}
      <li>
        <span class="grow"><strong>{u.mount}</strong>
          <small>{u.device}{u.model ? ` · ${u.model}` : ''}{u.fs ? ` · ${u.fs}` : ''}{u.read_only ? ` · ${$t('fl.readOnly')}` : ''}</small>
          <small>{gb(u.used_gb)} {$t('files.used')} · {gb(u.free_gb)} {$t('files.free')} · {gb(u.total_gb)}{u.percent != null ? ` · ${u.percent}%` : ''}</small>
        </span>
        {#if u.open_path}<button type="button" class="vl-btn vl-btn-sm" on:click={() => onOpen(u.open_path)}>{$t('files.open')}</button>
        {:else if u.can_release}<button type="button" class="vl-btn vl-btn-sm" on:click={() => onRelease(u.mount)}>{$t('files.release')}</button>{/if}
      </li>
    {/each}
  </ul>
  </Collapsible>

  <Collapsible id="arquivos-mounts" title={$t('files.dockerMounts')} badge={countBadge(volumes.length + mounts.length)} defaultOpen={false}>
    <Network size={16} slot="icon" />
  <p class="muted">{$t('files.dockerMounts.help')}</p>
  <ul class="rows">
    {#each volumes as v (v.name)}
      <li><span class="grow"><strong>{v.name}</strong><small>{v.source}</small></span>
        {#if v.open_path}<button type="button" class="vl-btn vl-btn-sm" on:click={() => onOpen(v.open_path)}>{$t('files.open')}</button>{/if}</li>
    {/each}
    {#each mounts as m (m.container + m.destination + m.source)}
      <li><span class="grow"><strong>{m.container}</strong> → {m.destination}
        <small>{m.source}{m.read_only ? ` · ${$t('fl.readOnly')}` : ''} · {m.state}</small></span>
        {#if m.open_path}<button type="button" class="vl-btn vl-btn-sm" on:click={() => onOpen(m.open_path)}>{$t('files.open')}</button>{/if}</li>
    {/each}
  </ul>
  </Collapsible>

  <Collapsible id="arquivos-compartilhamentos" title={$t('files.shares')} badge={countBadge(shares.length)} forceOpen={creating}>
    <button slot="actions" type="button" class="vl-btn vl-btn-sm" on:click={() => { creating = !creating; form.path = currentPath; }}>
      <Plus size={14} /> {$t('files.share.new')}</button>
  <p class="muted">{$t('files.shares.help')}{#if samba} Samba: {samba.state}.{/if}</p>
  <ul class="rows">
    {#each shares as share (share.kind + share.name)}
      <li>
        <span class="grow"><strong>{share.name}</strong> · {share.kind === 'samba' ? 'Samba' : 'WebDAV'} ·
          {share.enabled ? $t('files.share.on') : $t('files.share.off')}{share.read_only ? ` · ${$t('files.share.readOnly')}` : ''}
          <small>{share.path} · {share.username}</small><small>{share.url} — {share.url_note}</small></span>
        <button type="button" class="vl-btn vl-btn-sm" disabled={busy} on:click={() => toggle(share)}>
          {share.enabled ? $t('files.share.off') : $t('files.share.on')}</button>
        <button type="button" class="vl-btn vl-btn-sm vl-btn-danger" disabled={busy} on:click={() => revoke(share)}>
          <Trash2 size={14} /> {$t('files.share.revoke')}</button>
      </li>
    {/each}
  </ul>

  {#if creating}
    <form on:submit|preventDefault={create}>
      <label class="vl-field">{$t('files.share.name')}
        <input class="vl-input" bind:value={form.name} placeholder={$t('fl.shareNamePlaceholder')} autocapitalize="off" autocomplete="off" required /></label>
      <label class="vl-field">{$t('files.share.path')}
        <input class="vl-input" bind:value={form.path} placeholder={currentPath} autocapitalize="off" autocomplete="off" required /></label>
      <label class="vl-field">{$t('files.share.kind')}
        <select class="vl-input" bind:value={form.kind}>
          <option value="webdav">{$t('fl.webdavKind')}</option>
          <option value="samba">{$t('fl.sambaKind')}</option>
        </select></label>
      <label class="vl-field">{$t('files.share.user')}
        <input class="vl-input" bind:value={form.username} autocapitalize="off" autocomplete="off" required /></label>
      <label class="vl-field">{$t('files.share.password')}
        <input class="vl-input" type="password" bind:value={form.share_password} autocomplete="new-password" /></label>
      <label class="check"><input type="checkbox" bind:checked={form.read_only} /> {$t('files.share.readOnly')}</label>
      <label class="vl-field">{$t('files.share.adminPassword')}
        <input class="vl-input" type="password" bind:value={form.password} autocomplete="current-password" required /></label>
      <div class="row end">
        <button type="button" class="vl-btn" on:click={() => (creating = false)}>{$t('fl.cancel')}</button>
        <button class="vl-btn vl-btn-primary" disabled={busy}>{$t('files.share.create')}</button>
      </div>
    </form>
  {/if}
  </Collapsible>
</section>

<style>
  .panel { padding: 16px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; gap: 10px; }
  h2 { margin: 8px 0 0; font-size: 16px; display: flex; align-items: center; gap: 8px; }
  .head { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
  .muted, small { font-size: 13px; color: var(--vl-text-muted); }
  p { margin: 0; }
  .rows { list-style: none; margin: 0; padding: 0; }
  .rows li { display: flex; align-items: center; gap: 8px; padding: 8px 0; flex-wrap: wrap; }
  .rows li + li { border-top: 1px solid var(--vl-border); }
  .grow { flex: 1; min-width: 200px; overflow-wrap: anywhere; }
  small { display: block; }
  form { display: flex; flex-direction: column; gap: 12px; }
  .check { display: flex; gap: 8px; align-items: center; font-size: 14px; }
  .row { display: flex; gap: 8px; flex-wrap: wrap; }
  .end { justify-content: flex-end; }
  button { min-height: 44px; }
</style>
