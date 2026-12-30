<script>
  import { onMount } from 'svelte';
  import { Layers } from 'lucide-svelte';
  import { api, apiPost } from '../../../lib/api.js';
  import Loading from '../../../components/Loading.svelte';
  import PasswordDialog from '../../../components/PasswordDialog.svelte';

  // Unir volumes com mergerfs: a lista mostra quem pode entrar e por que os outros não podem.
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
        message = (await apiPost('/api/host/union/mount', { password, branches: picked, target, token: plan.token })).message ?? `União criada em ${target}.`;
        picked = []; plan = null;
      } else {
        message = (await apiPost('/api/host/union/unmount', { password, target: pending.target })).message ?? `União desfeita em ${pending.target}.`;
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
  <div class="panel-head"><h3><Layers size={16} /> Unir volumes</h3></div>
  <p class="muted">Junta volumes separados numa só pasta. Cada volume continua no próprio disco, com os arquivos que já tem. Nada é formatado nem apagado.</p>

  {#if message}<p class="msg-ok" role="status">{message}</p>{/if}

  {#if failed}
    <p class="msg-error" role="alert">Não foi possível ler os volumes do servidor.</p>
    <div><button class="vl-btn" on:click={load}>Tentar de novo</button></div>
  {:else if !data}
    <Loading inline text="Lendo os volumes…" />
  {:else}
    {#if data.unions.length}
      <h4>Uniões existentes</h4>
      <ul class="list">
        {#each data.unions as u}
          <li>
            <span>{u.target} ← {u.sources.join(', ')}</span>
            <button class="vl-btn vl-btn-danger" on:click={() => (pending = { kind: 'unmount', target: u.target })}>Desfazer união</button>
          </li>
        {/each}
      </ul>
    {/if}

    <h4>Volumes do servidor</h4>
    <ul class="list">
      {#each data.volumes as v}
        <li class:off={!v.eligible}>
          <label>
            <input type="checkbox" disabled={!v.eligible || planning} checked={picked.includes(v.mount)} on:change={() => toggle(v.mount)} />
            <span>{v.mount} · {v.fs} · disco {v.disks.join(', ')} · {v.percent}% usado</span>
          </label>
          {#if !v.eligible}<p class="reason">Não entra: {v.reasons.join('; ')}.</p>{/if}
        </li>
      {/each}
    </ul>

    <div class="form">
      <label>Destino da união <input class="vl-input" bind:value={target} on:input={() => (plan = null)} placeholder="/srv/todos" /></label>
      <button class="vl-btn" disabled={picked.length < 2 || planning} on:click={check}>{planning ? 'Conferindo…' : 'Conferir plano'}</button>
    </div>

    {#if error && !pending}<p class="msg-error" role="alert">{error}</p>{/if}

    {#if plan}
      <div class="plan">
        <h4>Plano</h4>
        {#each plan.errors as e}<p class="msg-error">{e}</p>{/each}
        {#each plan.warnings as w}<p class="muted">{w}</p>{/each}
        {#if plan.can_apply}
          <p>Vai unir {plan.branches.map((b) => `${b.mount} (disco ${b.disks.join(', ')})`).join(' e ')} em <strong>{plan.target}</strong>.</p>
          <button class="vl-btn vl-btn-primary" on:click={() => (pending = { kind: 'mount' })}>Unir volumes</button>
        {/if}
      </div>
    {/if}
  {/if}
</div>

{#if pending?.kind === 'mount' && plan}
  <PasswordDialog
    title="Unir volumes"
    text={`Une ${picked.join(', ')} em ${plan.target}. Os arquivos continuam em cada disco. Desfazer depois é possível pelo painel.`}
    button="Unir agora" {busy} {error} onConfirm={run} onCancel={() => (pending = null)} />
{:else if pending?.kind === 'unmount'}
  <PasswordDialog
    title="Desfazer união"
    text={`Desfaz a união em ${pending.target}. Os volumes voltam a aparecer separados. Nenhum arquivo é apagado.`}
    button="Desfazer agora" {busy} {error} onConfirm={run} onCancel={() => (pending = null)} />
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
