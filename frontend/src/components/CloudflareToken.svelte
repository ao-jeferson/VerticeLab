<script>
  // Token da API da Cloudflare, para o painel criar endereços no túnel. O valor só vai: a API nunca o devolve.
  import { ExternalLink } from 'lucide-svelte';
  import { apiPost } from '../lib/api.js';
  import Loading from './Loading.svelte';
  export let permissions = '';
  export let onSaved = () => {};

  let value = '', busy = false, error = '';
  async function save() {
    busy = true; error = '';
    try {
      await apiPost('/api/cloudflare/token', { token: value });
      value = '';
      onSaved();
    } catch (e) { error = e.message; }
    busy = false;
  }
</script>

<form on:submit|preventDefault={save}>
  <p>Crie um token em <a href="https://dash.cloudflare.com/profile/api-tokens" target="_blank" rel="noopener">API Tokens <ExternalLink size={12} /></a>, com um token personalizado e só estas permissões: {permissions}. Não é o token do túnel.</p>
  <label>Token da API da Cloudflare
    <input class="vl-input" type="password" autocomplete="off" bind:value required disabled={busy} />
  </label>
  {#if error}<p class="error" role="alert">{error}</p>{/if}
  <button class="vl-btn vl-btn-sm vl-btn-primary" type="submit" disabled={busy || !value.trim()}>{#if busy}<Loading inline text="Conferindo…" />{:else}Salvar token{/if}</button>
</form>

<style>
  form { display: flex; flex-direction: column; align-items: flex-start; gap: 10px; font-size: 13px; width: 100%; }
  label { display: flex; flex-direction: column; gap: 5px; width: min(100%, 420px); }
  p { margin: 0; overflow-wrap: anywhere; }
  a { color: var(--vl-accent-text); text-decoration: underline; }
  .error { color: var(--vl-red); }
  @media (max-width: 768px) { input { font-size: 16px; } }
</style>
