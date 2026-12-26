<script>
  // Cria um atalho no Início para um endereço de fora deste servidor.
  import Modal from './Modal.svelte';
  import Loading from './Loading.svelte';
  import { apiPost } from '../lib/api.js';
  import { shortcuts } from '../lib/live.js';
  export let onClose = () => {};
  let name = '';
  let url = '';
  let busy = false;
  let error = '';

  async function save() {
    busy = true; error = '';
    try {
      await apiPost('/api/shortcuts', { name, url });
      await shortcuts.refresh();
      onClose();
    } catch (e) { error = e.message; }
    busy = false;
  }
</script>

<Modal title="Novo atalho" {onClose}>
  <form on:submit|preventDefault={save}>
    <p>O atalho aparece no Início de todos os usuários, junto dos apps.</p>
    <!-- svelte-ignore a11y-autofocus -->
    <label>Nome <input class="vl-input" autofocus maxlength="60" placeholder="NAS da sala" bind:value={name} /></label>
    <label>Endereço <input class="vl-input" inputmode="url" autocapitalize="none" placeholder="http://192.168.0.20:8080" bind:value={url} /></label>
    {#if error}<p class="error" role="alert">{error}</p>{/if}
    <button class="vl-btn vl-btn-primary" disabled={busy || !name.trim() || !url.trim()}>{#if busy}<Loading inline text="Salvando…" />{:else}Criar atalho{/if}</button>
  </form>
</Modal>

<style>
  form { display: flex; flex-direction: column; align-items: flex-start; gap: 14px; }
  label { display: flex; flex-direction: column; gap: 6px; width: 100%; font-size: 12.5px; color: var(--vl-text-muted); }
  p { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  .error { color: var(--vl-red); }
</style>
