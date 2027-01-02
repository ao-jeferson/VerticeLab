<script>
  // Envia um arquivo por vez. O que já existe na pasta espera a pessoa mandar substituir.
  import { onDestroy, onMount } from 'svelte';
  import { t } from '../../lib/i18n.js';
  import { formatBytes } from '../../lib/format.js';
  import { joinPath, sendFile } from '../../lib/files.js';
  import Modal from '../Modal.svelte';

  export let files;
  export let dir;
  export let existing; // nomes já presentes na pasta
  export let limit;
  export let onSent = () => {};
  export let onClose = () => {};

  let modal, current = null, stopped = false;
  let items = files.map((file) => ({
    file, name: file.name, overwrite: false, progress: 0, error: '',
    state: file.size > limit ? 'error' : existing.includes(file.name) ? 'exists' : 'waiting',
  }));
  items.forEach((i) => { if (i.state === 'error') i.error = $t('fl.biggerThan').replace('{size}', formatBytes(limit)); });

  async function run() {
    if (current) return;
    let item;
    while (!stopped && (item = items.find((i) => i.state === 'waiting'))) {
      item.state = 'sending'; item.progress = 0; items = items;
      current = sendFile(joinPath(dir, item.name), item.file, item.overwrite, (p) => { item.progress = p; items = items; });
      try {
        await current.done;
        item.state = 'done';
        onSent();
      } catch (e) {
        item.state = e.code === 'exists' ? 'exists' : 'error';
        item.error = e.message;
      }
      current = null; items = items;
    }
  }

  function replace(item) {
    item.overwrite = true; item.state = 'waiting'; items = items;
    run();
  }

  function cancel() {
    items.forEach((i) => { if (i.state === 'waiting') { i.state = 'error'; i.error = $t('fl.uploadCanceled'); } });
    current?.cancel();
  }

  onMount(run);
  onDestroy(() => { stopped = true; current?.cancel(); });
</script>

<svelte:window on:beforeunload={(e) => { if (current) e.preventDefault(); }} />

<Modal bind:this={modal} title={$t('fl.uploadTitle')} canClose={() => !current} {onClose}>
  <div class="box">
    <p class="muted">{$t('fl.uploadTo').replace('{dir}', dir)}</p>
    <ul>
      {#each items as item}
        <li>
          <div class="line"><span class="name">{item.name}</span><span class="muted">{formatBytes(item.file.size)}</span></div>
          {#if item.state === 'sending'}
            <div class="vl-progress" role="progressbar" aria-label={$t('fl.uploadOf').replace('{name}', item.name)} aria-valuenow={item.progress} aria-valuemin="0" aria-valuemax="100"><i style="width: {item.progress}%"></i></div>
            <span class="muted">{item.progress < 100 ? `${item.progress}%` : $t('fl.writing')}</span>
          {:else if item.state === 'exists'}
            <div class="line"><span class="warn">{$t('fl.alreadyExists')}</span><button type="button" class="vl-btn vl-btn-sm vl-btn-danger" on:click={() => replace(item)}>{$t('fl.replace')}</button></div>
          {:else if item.state === 'error'}
            <span class="error" role="alert">{item.error}</span>
          {:else}
            <span class="muted">{item.state === 'done' ? $t('fl.sent') : $t('fl.queued')}</span>
          {/if}
        </li>
      {/each}
    </ul>
    <div class="row">
      {#if current}<button type="button" class="vl-btn" on:click={cancel}>{$t('fl.cancelUpload')}</button>
      {:else}<button type="button" class="vl-btn vl-btn-primary" on:click={() => modal.close()}>{$t('fl.close')}</button>{/if}
    </div>
  </div>
</Modal>

<style>
  .box, ul, li { display: flex; flex-direction: column; }
  .box { gap: 14px; font-size: 14px; }
  p, ul { margin: 0; padding: 0; }
  ul { gap: 12px; }
  li { gap: 4px; }
  .line { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
  .name, .muted { overflow-wrap: anywhere; }
  .muted { font-size: 13px; color: var(--vl-text-muted); }
  .warn { color: var(--vl-amber); }
  .error { color: var(--vl-red); }
  .row { display: flex; justify-content: flex-end; }
</style>
