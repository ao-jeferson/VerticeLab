<script>
  import { onMount } from 'svelte';
  import { Layers } from 'lucide-svelte';
  import { t, locale } from '../../../lib/i18n.js';
  import { api, apiPost } from '../../../lib/api.js';
  import Loading from '../../../components/Loading.svelte';
  import PasswordDialog from '../../../components/PasswordDialog.svelte';

  // União de volumes com mergerfs: a lista mostra quem pode entrar e por que os outros não podem.
  // Nada é formatado nem apagado. Cada passo pede a senha e a conferência do plano.
  export let onDone = () => {};

  let data = null, failed = false;
  let picked = [];
  let target = '/srv/todos';
  let plan = null, planning = false;
  let pending = null, busy = false, error = '', message = '';

  async function load() {
    failed = false;
    try { data = await api('/api/host/union/candidates'); } catch { failed = true; }
  }

  function toggle(mount) {
    picked = picked.includes(mount) ? picked.filter((m) => m !== mount) : [...picked, mount];
    plan = null;
  }

  async function check() {
    planning = true; error = ''; plan = null;
    try { plan = await apiPost('/api/host/union/plan', { branches: picked, target }); }
    catch (e) { error = e.message; }
    finally { planning = false; }
  }

  async function run(password) {
    busy = true; error = '';
    try {
      if (pending.kind === 'mount') {
        message = (await apiPost('/api/host/union/mount', { password, branches: picked, target, token: plan.token })).message ?? $t('cfg.union.created').replace('{target}', target);
        picked = []; plan = null;
      } else {
        message = (await apiPost('/api/host/union/unmount', { password, target: pending.target })).message ?? $t('cfg.union.undone').replace('{target}', pending.target);
      }
      pending = null;
      await load();
      onDone();
    } catch (e) { error = e.message; }
    finally { busy = false; }
  }

  onMount(load);
</script>

<div class="panel vl-glass">
  <div class="panel-head"><h3><Layers size={16} /> {$t('cfg.union.title')}</h3></div>
  <p class="muted">{$t('cfg.union.help')}</p>

  {#if message}<p class="msg-ok" role="status">{message}</p>{/if}

  {#if failed}
    <p class="msg-error" role="alert">{$t('cfg.union.readError')}</p>
    <div><button class="vl-btn" on:click={load}>{$t('common.retry')}</button></div>
  {:else if !data}
    <Loading inline text={$t('cfg.union.reading')} />
  {:else}
    {#if data.unions.length}
      <h4>{$t('cfg.union.existing')}</h4>
      <ul class="list">
        {#each data.unions as u}
          <li>
            <span>{u.target} ← {u.sources.join(', ')}</span>
            <button class="vl-btn vl-btn-danger" on:click={() => (pending = { kind: 'unmount', target: u.target })}>{$t('cfg.union.undo')}</button>
          </li>
        {/each}
      </ul>
    {/if}

    <h4>{$t('cfg.union.serverVolumes')}</h4>
    <ul class="list">
      {#each data.volumes as v}
        <li class:off={!v.eligible}>
          <label>
            <input type="checkbox" disabled={!v.eligible || planning} checked={picked.includes(v.mount)} on:change={() => toggle(v.mount)} />
            <span>{$t('cfg.union.volumeLine').replace('{mount}', v.mount).replace('{fs}', v.fs).replace('{disks}', v.disks.join(', ')).replace('{percent}', v.percent.toLocaleString($locale))}</span>
          </label>
          {#if !v.eligible}<p class="reason">{$t('cfg.union.notIncluded').replace('{reasons}', v.reasons.join('; '))}</p>{/if}
        </li>
      {/each}
    </ul>

    <div class="form">
      <label>{$t('cfg.union.target')} <input class="vl-input" bind:value={target} on:input={() => (plan = null)} placeholder="/srv/todos" /></label>
      <button class="vl-btn" disabled={picked.length < 2 || planning} on:click={check}>{$t(planning ? 'cfg.union.checking' : 'cfg.union.checkPlan')}</button>
    </div>

    {#if error && !pending}<p class="msg-error" role="alert">{error}</p>{/if}

    {#if plan}
      <div class="plan">
        <h4>{$t('cfg.union.plan')}</h4>
        {#each plan.errors as e}<p class="msg-error">{e}</p>{/each}
        {#each plan.warnings as w}<p class="muted">{w}</p>{/each}
        {#if plan.can_apply}
          <p>{$t('cfg.union.willJoin').replace('{branches}', plan.branches.map((b) => $t('cfg.union.branchDisk').replace('{mount}', b.mount).replace('{disks}', b.disks.join(', '))).join($t('cfg.union.and'))).replace('{target}', plan.target)}</p>
          <button class="vl-btn vl-btn-primary" on:click={() => (pending = { kind: 'mount' })}>{$t('cfg.union.title')}</button>
        {/if}
      </div>
    {/if}
  {/if}
</div>

{#if pending?.kind === 'mount' && plan}
  <PasswordDialog
    title={$t('cfg.union.title')}
    text={$t('cfg.union.joinText').replace('{picked}', picked.join(', ')).replace('{target}', plan.target)}
    button={$t('cfg.union.joinNow')} {busy} {error} onConfirm={run} onCancel={() => (pending = null)} />
{:else if pending?.kind === 'unmount'}
  <PasswordDialog
    title={$t('cfg.union.undo')}
    text={$t('cfg.union.undoText').replace('{target}', pending.target)}
    button={$t('cfg.union.undoNow')} {busy} {error} onConfirm={run} onCancel={() => (pending = null)} />
{/if}

<style>
  .panel { padding: 18px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; gap: 12px; }
  .panel-head h3 { margin: 0; display: flex; align-items: center; gap: 8px; font-size: 15px; }
  h4 { margin: 4px 0 0; font-size: 14px; }
  .muted, .reason { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  .list { list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; gap: 8px; }
  .list li { display: flex; flex-direction: column; gap: 4px; }
  .list li.off span { color: var(--vl-text-muted); }
  .list label { display: flex; gap: 8px; align-items: flex-start; font-size: 14px; overflow-wrap: anywhere; }
  .form { display: flex; flex-wrap: wrap; gap: 10px; align-items: flex-end; }
  .form label { display: flex; flex-direction: column; gap: 6px; font-size: 13px; }
  .plan { display: flex; flex-direction: column; gap: 8px; }
  .msg-error { color: var(--vl-red); font-size: 13px; margin: 0; }
  .msg-ok { color: var(--vl-green, inherit); font-size: 13px; margin: 0; }
</style>
