<script>
  // Um item da pasta: prévia da imagem, baixar, renomear e apagar.
  import { Download, Pencil, Trash2 } from 'lucide-svelte';
  import { api, apiPost } from '../../lib/api.js';
  import { t, locale } from '../../lib/i18n.js';
  import { downloadUrl, imageUrl, isImage, joinPath, nameError } from '../../lib/files.js';
  import { formatBytes } from '../../lib/format.js';
  import Modal from '../Modal.svelte';
  import Loading from '../Loading.svelte';

  export let entry;
  export let dir;
  export let onChanged = () => {};
  export let onClose = () => {};

  const path = joinPath(dir, entry.name);
  const folder = entry.kind === 'dir';
  const image = entry.kind === 'file' && isImage(entry.name);
  let modal, mode = '', name = entry.name, typed = '', busy = false, error = '', picture = 'loading';
  let details = null, hash = '', confirmRename = false;

  async function loadDetails() {
    try { details = await api(`/api/files/details?path=${encodeURIComponent(path)}`); }
    catch (e) { error = e.message; }
  }
  loadDetails();

  async function loadHash() {
    busy = true;
    try { hash = (await api(`/api/files/hash?path=${encodeURIComponent(path)}`)).sha256; }
    catch (e) { error = e.message; }
    finally { busy = false; }
  }

  function open(next) { mode = next; error = ''; }

  async function send(url, body, message) {
    if (busy) return;
    busy = true; error = '';
    try {
      await apiPost(url, body);
      onChanged(message);
    } catch (e) { error = e.message; busy = false; }
  }

  function rename() {
    error = nameError(name);
    if (!error) send('/api/files/rename', { path, name }, $t('fl.renamedTo').replace('{old}', entry.name).replace('{name}', name));
  }

  const remove = () => send('/api/files/delete', { path, confirm: folder ? typed : entry.name }, $t('fl.deletedItem').replace('{name}', entry.name));
</script>

<Modal bind:this={modal} title={entry.name} wide={image && !mode} canClose={() => !busy} {onClose}>
  <div class="box">
    <p class="muted">{path}{entry.kind === 'file' ? ` · ${formatBytes(entry.size)}` : ''}</p>
    {#if image && !mode}
      {#if picture === 'loading'}<Loading text={$t('fl.openingImage')} />{/if}
      {#if picture === 'error'}<p class="vl-alert vl-alert-amber" role="alert">{$t('fl.imageError')}</p>
      {:else}<img class:hidden={picture === 'loading'} src={imageUrl(path)} alt={entry.name} on:load={() => (picture = 'ready')} on:error={() => (picture = 'error')} />{/if}
    {/if}

    {#if mode === 'rename'}
      <form on:submit|preventDefault={rename}>
        <label class="vl-field">{$t('fl.newName')}
          <!-- svelte-ignore a11y-autofocus -->
          <input class="vl-input" autofocus autocapitalize="off" autocomplete="off" spellcheck="false" maxlength="255" bind:value={name} disabled={busy} />
          <small>{$t('fl.renameHelp')}</small>
          {#if folder}<label class="check"><input type="checkbox" bind:checked={confirmRename} /> {$t('fl.renameFolderWarn')}</label>{/if}
        </label>
        {#if error}<p class="vl-alert vl-alert-red" role="alert">{error}</p>{/if}
        <div class="row end">
          <button type="button" class="vl-btn" disabled={busy} on:click={() => open('')}>{$t('fl.cancel')}</button>
          <button class="vl-btn vl-btn-primary" disabled={busy || !name || name === entry.name || (folder && !confirmRename)}>{#if busy}<Loading inline />{/if} {$t('fl.rename')}</button>
        </div>
      </form>
    {:else if mode === 'delete'}
      <form on:submit|preventDefault={remove}>
        <p>{folder ? $t('fl.deleteFolderWarn') : entry.kind === 'link' ? $t('fl.deleteLinkWarn') : $t('fl.deleteFileWarn')} {$t('fl.noUndo')}</p>
        {#if folder}
          <label class="vl-field"><span>{$t('fl.typeNameBefore')} <strong>{entry.name}</strong> {$t('fl.typeNameAfter')}</span>
            <!-- svelte-ignore a11y-autofocus -->
            <input class="vl-input" autofocus autocapitalize="off" autocomplete="off" spellcheck="false" bind:value={typed} disabled={busy} />
          </label>
        {/if}
        {#if error}<p class="vl-alert vl-alert-red" role="alert">{error}</p>{/if}
        <div class="row end">
          <button type="button" class="vl-btn" disabled={busy} on:click={() => open('')}>{$t('fl.cancel')}</button>
          <button class="vl-btn vl-btn-danger" disabled={busy || (folder && typed !== entry.name)}>{#if busy}<Loading inline />{/if} {$t('fl.delete')}</button>
        </div>
      </form>
    {:else}
      {#if details}
        <dl class="details" aria-label={$t('files.details')}>
          <div><dt>{$t('files.details')}</dt><dd>{details.kind} · {formatBytes(details.size)}{details.entries != null ? ` · ${$t('fl.itemsCount').replace('{count}', details.entries)}${details.entries_partial ? '+' : ''}` : ''}</dd></div>
          <div><dt>{$t('fl.permissions')}</dt><dd>{details.mode} · {$t('fl.owner').replace('{uid}', details.uid).replace('{gid}', details.gid)}</dd></div>
          <div><dt>{$t('fl.modified')}</dt><dd>{new Date(details.mtime * 1000).toLocaleString($locale)}</dd></div>
          <div><dt>{$t('fl.createdInode')}</dt><dd>{new Date(details.ctime * 1000).toLocaleString($locale)} · {details.inode}</dd></div>
          {#if hash}<div><dt>SHA-256</dt><dd class="hash">{hash}</dd></div>{/if}
        </dl>
      {/if}
      <div class="row">
        {#if entry.kind === 'file'}<button type="button" class="vl-btn" disabled={busy} on:click={loadHash}>{$t('files.hash')}</button>{/if}
        {#if entry.kind === 'file'}<a class="vl-btn" href={downloadUrl(path)} download={entry.name}><Download size={14} /> {$t('fl.download')}</a>{/if}
        <button type="button" class="vl-btn" on:click={() => open('rename')}><Pencil size={14} /> {$t('fl.rename')}</button>
        <button type="button" class="vl-btn vl-btn-danger" on:click={() => open('delete')}><Trash2 size={14} /> {$t('fl.delete')}</button>
      </div>
    {/if}
  </div>
</Modal>

<style>
  .box, form { display: flex; flex-direction: column; gap: 14px; font-size: 14px; }
  p { margin: 0; overflow-wrap: anywhere; }
  .muted { font-size: 13px; color: var(--vl-text-muted); }
  img { max-width: 100%; max-height: 62vh; margin: 0 auto; border-radius: var(--vl-radius-sm); }
  .hidden { display: none; }
  .row { display: flex; gap: 8px; flex-wrap: wrap; }
  .end { justify-content: flex-end; }
  a { text-decoration: none; }
  .details { margin: 0; display: flex; flex-direction: column; gap: 6px; }
  .details div { display: flex; gap: 12px; flex-wrap: wrap; }
  .details dt { min-width: 130px; color: var(--vl-text-muted); }
  .details dd { margin: 0; overflow-wrap: anywhere; }
  .hash { font-family: monospace; font-size: 12px; }
  .check { display: flex; gap: 8px; align-items: flex-start; font-size: 13px; }
</style>
