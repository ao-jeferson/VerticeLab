<script>
  // Recriar o app: mostra o docker-compose.yml publicado e só depois pede o deploy de novo ao Komodo.
  import { api, apiPost } from '../../lib/api.js';
  import { apps, containers } from '../../lib/live.js';
  import Modal from '../Modal.svelte';
  import Loading from '../Loading.svelte';
  export let name;

  let open = false;
  let yaml = '';
  let loading = false;
  let busy = false;
  let error = '';
  let message = '';

  async function show() {
    open = true; loading = true; error = ''; message = '';
    try {
      yaml = (await api(`/api/apps/${encodeURIComponent(name)}/compose`)).yaml;
    } catch (e) {
      error = e.message;
    } finally {
      loading = false;
    }
  }

  async function recreate() {
    busy = true; error = '';
    try {
      const r = await apiPost(`/api/apps/${encodeURIComponent(name)}/redeploy`, { accept_data_loss: false });
      message = r.message;
      apps.refresh();
      containers.refresh();
    } catch (e) {
      error = e.message;
    } finally {
      busy = false;
    }
  }
</script>

<button class="vl-btn vl-btn-sm" type="button" on:click={show}>Recriar…</button>

{#if open}
  <Modal title={`Recriar ${name}`} wide onClose={() => (open = false)}>
    <p class="hint">Confira o arquivo antes. Recriar sobe o app de novo com este docker-compose.yml, do Git. Para mudar o arquivo, edite a aba YAML na Loja e publique.</p>
    {#if loading}
      <Loading text="Lendo o arquivo…" />
    {:else if yaml}
      <textarea class="yaml" readonly aria-label="docker-compose.yml publicado" wrap="off" spellcheck="false">{yaml}</textarea>
    {/if}
    {#if error}<p class="err" role="alert">{error}</p>{/if}
    {#if message}<p class="ok" role="status">{message}</p>{/if}
    <div class="actions">
      <button class="vl-btn vl-btn-primary" type="button" disabled={busy || loading || !yaml || !!message} on:click={recreate}>{busy ? 'Recriando…' : 'Recriar com este arquivo'}</button>
    </div>
  </Modal>
{/if}

<style>
  .hint { font-size: 13px; color: var(--vl-text-muted); margin: 0 0 12px; }
  .yaml { width: 100%; min-height: 40vh; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 12px; line-height: 1.5; white-space: pre; }
  .actions { margin-top: 14px; }
  .err { color: var(--vl-danger, #c0392b); font-size: 13px; }
  .ok { font-size: 13px; }
</style>
