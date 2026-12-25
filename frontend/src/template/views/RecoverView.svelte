<script>
  import { createEventDispatcher } from 'svelte';
  import { apiPost } from '../../lib/api.js';
  import Loading from '../../components/Loading.svelte';

  export let onBack = () => {};
  const dispatch = createEventDispatcher();

  let step = 'request';
  let username = '', code = '', next = '', confirm = '';
  let busy = false, err = '', info = '';

  async function requestCode() {
    err = ''; busy = true;
    try {
      const r = await apiPost('/api/auth/recover/request', { username: username.trim() });
      info = r.message;
      step = 'confirm';
    } catch (e) { err = e.message; }
    finally { busy = false; }
  }

  async function confirmReset() {
    err = '';
    if (next !== confirm) { err = 'As senhas não conferem.'; return; }
    busy = true;
    try {
      await apiPost('/api/auth/recover/confirm', { username: username.trim(), code: code.trim(), new_password: next });
      info = 'Senha redefinida. Entre com a nova senha.';
      step = 'done';
      dispatch('reset');
    } catch (e) { err = e.message; }
    finally { busy = false; }
  }
</script>

<div class="recover">
  <h2>Recuperar senha</h2>

  {#if step === 'request'}
    <form class="login-form" on:submit|preventDefault={requestCode}>
      <p class="muted">Informe o usuário. Um código de 6 dígitos é enviado pelos canais de notificação ligados e vale por 15 minutos.</p>
      <label class="field">Usuário <input class="vl-input" bind:value={username} autocomplete="username" required /></label>
      {#if err}<p class="rec-error" role="alert">{err}</p>{/if}
      <button class="vl-btn vl-btn-primary vl-btn-lg full-btn" type="submit" disabled={busy}>{#if busy}<Loading inline text="Enviando…" />{:else}Enviar código{/if}</button>
    </form>

  {:else if step === 'confirm'}
    <form class="login-form" on:submit|preventDefault={confirmReset}>
      {#if info}<p class="muted" role="status">{info}</p>{/if}
      <label class="field">Código <input class="vl-input" inputmode="numeric" maxlength="6" bind:value={code} autocomplete="one-time-code" required /></label>
      <label class="field">Nova senha <input class="vl-input" type="password" bind:value={next} autocomplete="new-password" required /></label>
      <label class="field">Confirmar nova senha <input class="vl-input" type="password" bind:value={confirm} autocomplete="new-password" required /></label>
      {#if err}<p class="rec-error" role="alert">{err}</p>{/if}
      <button class="vl-btn vl-btn-primary vl-btn-lg full-btn" type="submit" disabled={busy}>{#if busy}<Loading inline text="Salvando…" />{:else}Redefinir senha{/if}</button>
      <button class="link-plain" type="button" on:click={requestCode}>Reenviar código</button>
    </form>

  {:else}
    <p class="muted">{info}</p>
  {/if}

  <button class="link-plain back" type="button" on:click={onBack}>Voltar ao login</button>
</div>

<style>
  .recover { display: flex; flex-direction: column; gap: 14px; }
  .recover h2 { margin: 0; font-size: 18px; }
  .login-form { display: flex; flex-direction: column; gap: 12px; }
  .field { display: flex; flex-direction: column; gap: 6px; font-size: 12.5px; color: var(--vl-text-muted); }
  .muted { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  .rec-error { margin: 0; color: var(--vl-red); font-size: 13px; }
  .link-plain { background: none; border: 0; padding: 0; font: inherit; color: var(--vl-accent-text); cursor: pointer; align-self: flex-start; }
  .back { margin-top: 4px; }
</style>
