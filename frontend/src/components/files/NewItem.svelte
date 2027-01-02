<script>
  import { apiPost } from '../../lib/api.js';
  import { t } from '../../lib/i18n.js';
  import { joinPath, nameError } from '../../lib/files.js';
  import Modal from '../Modal.svelte';
  import Loading from '../Loading.svelte';

  export let kind; // 'file' ou 'dir'
  export let dir;
  export let onCreated = () => {};
  export let onClose = () => {};

  let modal, name = '', busy = false, error = '';

  async function submit() {
    error = nameError(name);
    if (error || busy) return;
    busy = true;
    try {
      await apiPost('/api/files/create', { path: joinPath(dir, name), kind });
      onCreated($t(kind === 'dir' ? 'fl.folderCreated' : 'fl.fileCreated').replace('{name}', name));
    } catch (e) { error = e.message; busy = false; }
  }
</script>

<Modal bind:this={modal} title={kind === 'dir' ? $t('fl.newFolder') : $t('fl.newFile')} canClose={() => !busy} {onClose}>
  <form on:submit|preventDefault={submit}>
    <label class="vl-field">{$t('fl.name')}
      <!-- svelte-ignore a11y-autofocus -->
      <input class="vl-input" autofocus autocapitalize="off" autocomplete="off" spellcheck="false" maxlength="255" aria-invalid={!!error} bind:value={name} on:input={() => (error = '')} />
      <small>{$t('fl.inFolder').replace('{dir}', dir)}</small>
      {#if error}<small class="vl-error" role="alert">{error}</small>{/if}
    </label>
    <div class="row">
      <button type="button" class="vl-btn" disabled={busy} on:click={() => modal.close()}>{$t('fl.cancel')}</button>
      <button class="vl-btn vl-btn-primary" disabled={busy || !name}>{#if busy}<Loading inline />{/if} {$t('fl.create')}</button>
    </div>
  </form>
</Modal>

<style>
  form { display: flex; flex-direction: column; gap: 16px; }
  small { overflow-wrap: anywhere; }
  .row { display: flex; justify-content: flex-end; gap: 8px; }
</style>
