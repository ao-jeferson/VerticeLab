<script>
  import { tick } from 'svelte';
  import { KeyRound } from 'lucide-svelte';
  import { apiPost } from '../../../lib/api.js';
  import Loading from '../../../components/Loading.svelte';
  export let me;

  let open = false;
  let busy = false;
  let error = '';
  let done = null;
  let current = '', next = '', confirm = '';
  let first;

  async function start() {
    open = true; done = null; error = '';
    await tick();
    first.focus();
  }

  function close() {
    open = false; error = '';
    current = next = confirm = '';
  }

  async function save() {
    error = '';
    if (next !== confirm) { error = 'As senhas não conferem.'; return; }
    busy = true;
    try {
      done = await apiPost('/api/auth/password', { current, new: next });
      close();
    } catch (e) { error = e.message; }
    busy = false;
  }
</script>

{#if done}<p class="msg" class:warn={done.warnings?.length} role="status">{done.message}</p>{/if}
{#if open}
  <form on:submit|preventDefault={save}>
    <!-- O gerenciador de senhas precisa saber de quem é a senha. -->
    <input type="text" autocomplete="username" value={me.username} readonly hidden />
    <label>Senha atual <input class="vl-input" type="password" autocomplete="current-password" bind:this={first} bind:value={current} disabled={busy} required /></label>
    <label>Nova senha <input class="vl-input" type="password" autocomplete="new-password" bind:value={next} disabled={busy} required /></label>
    <label>Confirmar nova senha <input class="vl-input" type="password" autocomplete="new-password" bind:value={confirm} disabled={busy} required /></label>
    <p class="muted">Suas outras sessões serão encerradas.{me.role === 'admin' ? ' Se esta for a conta principal, a senha também muda no Komodo e no Kopia.' : ''}</p>
    {#if error}<p class="msg error" role="alert">{error}</p>{/if}
    <div class="actions">
      <button class="vl-btn vl-btn-primary" disabled={busy}>{#if busy}<Loading inline text="Salvando…" />{:else}Salvar nova senha{/if}</button>
      <button type="button" class="vl-btn" disabled={busy} on:click={close}>Cancelar</button>
    </div>
  </form>
{:else}
  <button type="button" class="vl-btn" on:click={start}><KeyRound size={14} /> Trocar senha</button>
{/if}

<style>
  form { display: flex; flex-direction: column; gap: 12px; width: min(360px, 100%); }
  label { display: flex; flex-direction: column; gap: 6px; font-size: 12.5px; color: var(--vl-text-muted); }
  p { margin: 0; }
  .muted { font-size: 12.5px; color: var(--vl-text-muted); }
  .msg { font-size: 13px; color: var(--vl-green); overflow-wrap: anywhere; }
  .msg.warn { color: var(--vl-amber); }
  .msg.error { color: var(--vl-red); }
  .actions { display: flex; flex-wrap: wrap; gap: 8px; }
  button { align-self: flex-start; }
</style>
