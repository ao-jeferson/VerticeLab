<script>
  import { Trash2 } from 'lucide-svelte';
  import { apiPost } from '../../lib/api.js';
  import { shortcuts } from '../../lib/live.js';
  import { appPanel } from '../../template/store.js';
  import { t } from '../../lib/i18n.js';
  export let app;
  let busy = false;
  let error = '';

  async function remove() {
    busy = true; error = '';
    try {
      await apiPost(`/api/shortcuts/${encodeURIComponent(app.id)}`, {}, 'DELETE');
      await shortcuts.refresh();
      appPanel.set(null);
    } catch (e) { error = e.message; }
    busy = false;
  }
</script>

<button type="button" class="vl-btn vl-btn-danger" disabled={busy} on:click={remove}><Trash2 size={14} /> {$t('ap.shortcut.remove')}</button>
{#if error}<p role="alert">{error}</p>{/if}

<style>
  button { margin-top: 12px; }
  p { color: var(--vl-red); font-size: 13px; }
</style>
