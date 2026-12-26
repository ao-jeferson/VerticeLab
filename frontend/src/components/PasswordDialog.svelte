<script>
  // Confirmação com senha para ações que interrompem ou apagam algo no servidor.
  import Loading from './Loading.svelte';
  export let title;
  export let text;
  export let button;
  export let busy = false;
  export let error = '';
  export let onConfirm = () => {};
  export let onCancel = () => {};
  let password = '';

  function submit() {
    const value = password;
    password = '';
    onConfirm(value);
  }
</script>

<svelte:window on:keydown={(e) => e.key === 'Escape' && !busy && onCancel()} />

<div class="overlay">
  <form class="dialog" role="dialog" aria-modal="true" aria-labelledby="password-dialog-title" on:submit|preventDefault={submit}>
    <h3 id="password-dialog-title">{title}</h3>
    <p>{text}</p>
    <slot />
    <label>Sua senha
      <!-- svelte-ignore a11y-autofocus -->
      <input class="vl-input" type="password" autocomplete="current-password" autofocus bind:value={password} />
    </label>
    {#if error}<p class="error" role="alert">{error}</p>{/if}
    <div class="actions">
      <button type="button" class="vl-btn" disabled={busy} on:click={onCancel}>Cancelar</button>
      <button class="vl-btn vl-btn-danger" disabled={busy || !password}>{#if busy}<Loading inline />{/if} {button}</button>
    </div>
  </form>
</div>

<style>
  .overlay { position: fixed; inset: 0; z-index: 50; display: grid; place-items: center; padding: 16px; background: rgba(0, 0, 0, 0.6); }
  .dialog { width: min(420px, 100%); display: flex; flex-direction: column; gap: 14px; padding: 20px; border-radius: var(--vl-radius-lg); border: 1px solid var(--vl-border-strong); background: var(--vl-surface-solid); color: var(--vl-text); box-shadow: var(--vl-shadow); }
  h3 { margin: 0; font-size: 16px; }
  p { margin: 0; font-size: 13.5px; }
  .error { color: var(--vl-red); }
  label { display: flex; flex-direction: column; gap: 6px; font-size: 12.5px; color: var(--vl-text-muted); }
  .actions { display: flex; justify-content: flex-end; gap: 8px; flex-wrap: wrap; }
</style>
