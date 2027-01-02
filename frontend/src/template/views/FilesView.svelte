<script>
  // Arquivos do servidor, dentro das pastas liberadas. Só administradores; as regras ficam em app/host_files.py.
  import { onMount } from 'svelte';
  import { t, locale } from '../../lib/i18n.js';
  import { ChevronRight, Copy, File, FilePlus, Folder, FolderCog, FolderPlus, Image, Link2, Lock, HardDrive, MoreVertical, MoveRight, RotateCw, Search, Trash2, Upload } from 'lucide-svelte';
  import { api, apiPost } from '../../lib/api.js';
  import { breadcrumbs, filterEntries, isImage, joinPath, rootOf, SORTS, sortEntries } from '../../lib/files.js';
  import { formatBytes } from '../../lib/format.js';
  import { fileDraft, filesPath } from '../store.js';
  import Loading from '../../components/Loading.svelte';
  import FileEditor from '../../components/files/FileEditor.svelte';
  import NewItem from '../../components/files/NewItem.svelte';
  import ItemPanel from '../../components/files/ItemPanel.svelte';
  import UploadDialog from '../../components/files/UploadDialog.svelte';
  import FolderRoots from '../../components/files/FolderRoots.svelte';
  import SharesPanel from '../../components/files/SharesPanel.svelte';
  import Collapsible from '../../components/Collapsible.svelte';
  import { countBadge, searchForcesOpen } from '../../lib/collapse.js';

  let roots = [], bases = [], dir = null;
  let loading = true, error = '', info = '';
  let creating = ''; // 'file', 'dir' ou ''
  let choosingRoots = false;
  let selected = null; // item com as ações abertas
  let uploading = null, uploadLimit = 0, picker, dragging = false;
  let request = 0;
  let query = '', sort = 'name'; // busca e ordem só valem para a pasta aberta
  let chosen = new Set(), bulkConfirm = '', bulkBusy = false; // itens marcados para apagar juntos
  let destination = ''; // pasta de destino para copiar ou mover os itens marcados
  let sizing = false; // conta o tamanho da pasta aberta, que pode levar um tempo
  let dupes = null, looking = false; // arquivos iguais na pasta aberta, só leitura

  async function open(path) {
    const mine = ++request;
    loading = true; error = ''; info = '';
    try {
      const result = await api(`/api/files?path=${encodeURIComponent(path)}`);
      if (mine !== request) return;
      dir = result;
      filesPath.set(result.path);
      chosen = new Set(); bulkConfirm = ''; dupes = null;
    } catch (e) {
      // Mensagem técnica ("/api/files?...: HTTP 500") não ajuda quem usa o painel.
      if (mine === request) error = $t('fl.openError').replace('{error}', e.message.replace(/^\/api\/[^:]*: ?/, '')).trim();
    } finally { if (mine === request) loading = false; }
  }

  async function start() {
    loading = true; error = '';
    try {
      ({ roots, bases, upload_limit: uploadLimit } = await api('/api/files/roots'));
      const first = $filesPath && rootOf($filesPath, roots) ? $filesPath : roots[0];
      if (first) return await open(first);
    } catch (e) { error = e.message; }
    loading = false;
  }

  function openEntry(entry) {
    const path = joinPath(dir.path, entry.name);
    if (entry.kind === 'dir') open(path);
    else if (isImage(entry.name)) selected = entry;
    else fileDraft.set({ path });
  }

  const locked = (e) => e.protected || (e.kind !== 'dir' && e.kind !== 'file');
  const reason = (e) => e.protected ? $t('fl.protected')
    : e.kind === 'link' ? $t('fl.symlink') : $t('fl.special');
  const when = (seconds) => new Date(seconds * 1000).toLocaleString($locale, { dateStyle: 'short', timeStyle: 'short' });

  function rootsSaved(list) {
    roots = list;
    choosingRoots = false;
    if (!dir || !rootOf(dir.path, roots)) { dir = null; filesPath.set(''); if (roots.length) open(roots[0]); }
  }

  // Nome que não é UTF-8 chega com este caractere no lugar e não serve para achar o item no servidor.
  const manageable = (e) => !e.protected && !e.name.includes('\uFFFD');

  function send(list) {
    info = '';
    if (list.length) uploading = list;
  }

  function picked() {
    send([...picker.files]);
    picker.value = '';
  }

  const hasFiles = (e) => !!dir && [...(e.dataTransfer?.types ?? [])].includes('Files');

  function dropped(e) {
    dragging = false;
    if (!hasFiles(e)) return;
    e.preventDefault();
    const folders = [...e.dataTransfer.items].some((i) => i.webkitGetAsEntry?.()?.isDirectory);
    if (folders) { error = $t('fl.uploadFilesOnly'); return; }
    send([...e.dataTransfer.files]);
  }

  async function changed(message) {
    creating = ''; selected = null;
    await open(dir.path);
    info = message;
  }

  const pickable = (e) => manageable(e) && !locked(e);

  function toggle(e) {
    const next = new Set(chosen);
    if (next.has(e.name)) next.delete(e.name); else next.add(e.name);
    chosen = next;
  }

  async function deleteChosen() {
    bulkBusy = true; error = '';
    try {
      const paths = [...chosen].map((name) => joinPath(dir.path, name));
      const r = await apiPost('/api/files/delete-many', { paths, confirm: bulkConfirm });
      await changed($t(r.deleted === 1 ? 'fl.deletedOne' : 'fl.deletedMany').replace('{count}', r.deleted));
      if (r.failed.length) error = $t('fl.notDeleted').replace('{count}', r.failed.length).replace('{errors}', r.failed.map((f) => f.error).join(' '));
    } catch (e) { error = e.message; }
    finally { bulkBusy = false; }
  }

  // Copia ou move cada arquivo marcado. Um erro não para os outros: no fim, mostra o que ficou para trás.
  async function transfer(move) {
    bulkBusy = true; error = '';
    let done = 0; const failed = [];
    for (const name of chosen) {
      try {
        await apiPost('/api/files/copy', { path: joinPath(dir.path, name), dest_dir: destination.trim(), move, confirm: name });
        done += 1;
      } catch (e) { failed.push(`${name}: ${e.message}`); }
    }
    bulkBusy = false;
    await changed($t(move ? (done === 1 ? 'fl.movedOne' : 'fl.movedMany') : (done === 1 ? 'fl.copiedOne' : 'fl.copiedMany')).replace('{count}', done));
    if (failed.length) error = $t(move ? 'fl.notMoved' : 'fl.notCopied').replace('{errors}', failed.join('; '));
  }

  // Soma os arquivos da pasta aberta. Só lê: não mexe em nada.
  async function folderSize() {
    sizing = true; error = ''; info = '';
    try {
      const r = await api(`/api/files/size?path=${encodeURIComponent(dir.path)}`);
      const count = $t(r.files === 1 ? 'fl.fileOne' : 'fl.fileMany').replace('{count}', r.files);
      info = $t('fl.sizeInfo').replace('{size}', formatBytes(r.bytes)).replace('{count}', count).replace('{partial}', r.partial ? $t('fl.sizePartial') : '');
    } catch (e) { error = e.message; }
    finally { sizing = false; }
  }

  // Procura arquivos com o mesmo conteúdo dentro da pasta aberta. Só lê: não apaga nada.
  async function findDuplicates() {
    looking = true; error = ''; info = ''; dupes = null;
    try {
      dupes = await api(`/api/files/duplicates?path=${encodeURIComponent(dir.path)}`);
    } catch (e) { error = e.message; }
    finally { looking = false; }
  }

  onMount(start);

  $: shown = dir ? sortEntries(filterEntries(dir.entries, query), sort) : [];
  $: root = dir && rootOf(dir.path, roots);
  $: crumbs = root ? breadcrumbs(dir.path, root) : [];
</script>

<section class="page">
  <div class="page-head">
    <div>
      <h1>{$t('fl.title')}</h1>
      <p>{$t('fl.subtitle')}</p>
    </div>
    <button type="button" class="vl-btn" on:click={() => (choosingRoots = true)}><FolderCog size={15} /> {$t('fl.roots')}</button>
  </div>

  {#if roots.length > 1}
    <div class="roots" role="group" aria-label={$t('fl.roots')}>
      {#each roots as r (r)}
        <button type="button" class="vl-btn vl-btn-sm" class:active={r === root} aria-pressed={r === root} on:click={() => open(r)}>{r}</button>
      {/each}
    </div>
  {/if}

  <!-- Soltar arquivos é um atalho: o botão Enviar faz o mesmo pelo teclado. -->
  <!-- svelte-ignore a11y-no-static-element-interactions -->
  <div class="panel vl-glass" class:dragging on:dragover={(e) => { if (hasFiles(e)) { e.preventDefault(); dragging = true; } }} on:dragleave={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) dragging = false; }} on:drop={dropped}>
    {#if dir}
      <div class="bar">
        <nav class="crumbs" aria-label={$t('fl.path')}>
          {#each crumbs as c, i (c.path)}
            {#if i}<ChevronRight size={13} aria-hidden="true" />{/if}
            <button type="button" aria-current={i === crumbs.length - 1 ? 'page' : undefined} on:click={() => open(c.path)}>{c.label}</button>
          {/each}
        </nav>
        <div class="actions">
          <button type="button" class="vl-btn vl-btn-sm vl-btn-primary" on:click={() => picker.click()}><Upload size={14} /> {$t('fl.upload')}</button>
          <input type="file" multiple hidden bind:this={picker} on:change={picked} />
          <button type="button" class="vl-btn vl-btn-sm" on:click={() => (creating = 'file')}><FilePlus size={14} /> {$t('fl.newFile')}</button>
          <button type="button" class="vl-btn vl-btn-sm" on:click={() => (creating = 'dir')}><FolderPlus size={14} /> {$t('fl.newFolder')}</button>
          <button type="button" class="vl-btn vl-btn-sm" disabled={loading || looking} on:click={findDuplicates}><Copy size={14} /> {looking ? $t('fl.searching') : $t('fl.duplicates')}</button>
          <button type="button" class="vl-btn vl-btn-sm" disabled={loading || sizing} on:click={folderSize}><HardDrive size={14} /> {sizing ? $t('fl.counting') : $t('fl.folderSize')}</button>
          <button type="button" class="vl-btn vl-btn-sm" aria-label={$t('fl.refresh')} title={$t('fl.refresh')} disabled={loading} on:click={() => open(dir.path)}><RotateCw size={14} /></button>
        </div>
      </div>
    {/if}

    {#if error}<p class="vl-alert vl-alert-red" role="alert">{error}</p>{/if}
    {#if info}<p class="vl-alert vl-alert-green" role="status">{info}</p>{/if}

    {#if loading && !dir}
      <Loading text={$t('fl.readingFolder')} />
    {:else if dir}
      {#if dir.entries.length > 1}
        <div class="tools">
          <label class="search"><span class="vl-sr-only">{$t('fl.searchHere')}</span>
            <Search size={14} aria-hidden="true" />
            <input class="vl-input" type="search" placeholder={$t('fl.searchHere')} autocomplete="off" spellcheck="false" bind:value={query} />
          </label>
          <label class="sort"><span>{$t('fl.sortBy')}</span>
            <select class="vl-input" bind:value={sort}>
              {#each SORTS as s (s.key)}<option value={s.key}>{$t(s.labelKey)}</option>{/each}
            </select>
          </label>
        </div>
      {/if}
      {#if chosen.size}
        <div class="bulk" role="region" aria-label={$t('fl.chosen')}>
          <span>{chosen.size} {chosen.size === 1 ? $t('fl.chosenOne') : $t('fl.chosenMany')}</span>
          <button type="button" class="vl-btn vl-btn-sm" on:click={() => (chosen = new Set())}>{$t('fl.clearChoice')}</button>
          <label class="bulk-dest"><span>{$t('fl.destFolder')}</span>
            <input class="vl-input" placeholder={dir.path} autocomplete="off" spellcheck="false" bind:value={destination} />
          </label>
          <button type="button" class="vl-btn vl-btn-sm" disabled={bulkBusy || !destination.trim()} on:click={() => transfer(false)}><Copy size={14} /> {$t('fl.copy')}</button>
          <button type="button" class="vl-btn vl-btn-sm" disabled={bulkBusy || !destination.trim()} on:click={() => transfer(true)}><MoveRight size={14} /> {$t('fl.move')}</button>
          <label class="bulk-confirm"><span>{$t('fl.typeToConfirm').replace('{count}', chosen.size)}</span>
            <input class="vl-input" inputmode="numeric" autocomplete="off" bind:value={bulkConfirm} />
          </label>
          <button type="button" class="vl-btn vl-btn-sm vl-btn-danger" disabled={bulkBusy || bulkConfirm !== String(chosen.size)} on:click={deleteChosen}><Trash2 size={14} /> {$t('fl.deleteChosen')}</button>
        </div>
      {/if}
      <Collapsible id="arquivos-entradas" title={$t('fl.folderItems')} badge={countBadge(shown.length, dir.entries.length)} forceOpen={searchForcesOpen(query) || chosen.size > 0}>
      <ul class="entries" class:loading aria-busy={loading}>
        {#each shown as e (e.kind + e.name)}
          <li class:managed={manageable(e)}>
            {#if pickable(e)}<input type="checkbox" class="pick" aria-label={$t('fl.choose').replace('{name}', e.name)} checked={chosen.has(e.name)} disabled={loading} on:change={() => toggle(e)} />{/if}
            <button type="button" class="entry" disabled={loading || locked(e)} title={locked(e) ? reason(e) : undefined} on:click={() => openEntry(e)}>
              <span class="icon" class:folder={e.kind === 'dir'}>
                {#if e.protected}<Lock size={17} />{:else if e.kind === 'dir'}<Folder size={17} />{:else if e.kind === 'link'}<Link2 size={17} />{:else if isImage(e.name)}<Image size={17} />{:else}<File size={17} />{/if}
              </span>
              <span class="name">{e.name}{#if locked(e)}<small>{reason(e)}</small>{/if}</span>
              <span class="size">{e.kind === 'file' ? formatBytes(e.size) : ''}</span>
              <span class="date">{when(e.mtime)}</span>
            </button>
            {#if manageable(e)}<button type="button" class="vl-icon-btn" aria-label={$t('fl.actionsOf').replace('{name}', e.name)} title={$t('fl.actions')} disabled={loading} on:click={() => (selected = e)}><MoreVertical size={16} /></button>{/if}
          </li>
        {/each}
      </ul>
      </Collapsible>
      {#if dupes}
        <section class="dupes" aria-label={$t('fl.sameFiles')}>
          <Collapsible id="arquivos-duplicatas" title={$t('fl.sameFiles')} badge={countBadge(dupes.groups.length)}>
          <div class="bulk">
            <span>{dupes.total ? $t('fl.dupeGroups').replace('{count}', dupes.total).replace('{groups}', $t(dupes.total === 1 ? 'fl.groupOne' : 'fl.groupMany')).replace('{size}', formatBytes(dupes.wasted)) : $t('fl.noDupes')}</span>
            {#if dupes.partial}<small class="muted">{$t('fl.dupePartial')}</small>{/if}
            <button type="button" class="vl-btn vl-btn-sm" on:click={() => (dupes = null)}>{$t('fl.close')}</button>
          </div>
          {#each dupes.groups as g (g.paths.join('|'))}
            <div class="group">
              <strong>{$t('fl.each').replace('{size}', formatBytes(g.size))}</strong>
              <ul>{#each g.paths as p (p)}<li>{p}</li>{/each}</ul>
            </div>
          {/each}
          </Collapsible>
        </section>
      {/if}
      {#if !dir.entries.length}<div class="vl-empty"><Folder size={22} /><p>{$t('fl.emptyFolder')}</p></div>
      {:else if !shown.length}<p class="muted">{$t('fl.noneNamed').replace('{query}', query)}</p>{/if}
      {#if dir.truncated}<p class="muted">{$t('fl.truncated').replace('{count}', dir.entries.length)}</p>{/if}
    {:else if !roots.length && !error}
      <div class="vl-empty"><FolderCog size={22} /><p>{$t('fl.noRoots')}</p></div>
    {:else if error}
      <div><button type="button" class="vl-btn" on:click={start}>{$t('common.retry')}</button></div>
    {/if}
  </div>
  <SharesPanel currentPath={dir?.path ?? ''} onOpen={open} onRelease={(mount) => { choosingRoots = true; info = $t('fl.releaseUnit').replace('{mount}', mount); }} />
</section>

{#if $fileDraft}
  {#key $fileDraft.path}<FileEditor onSaved={() => dir && open(dir.path)} />{/key}
{/if}
{#if creating}<NewItem kind={creating} dir={dir.path} onCreated={changed} onClose={() => (creating = '')} />{/if}
{#if selected}<ItemPanel entry={selected} dir={dir.path} onChanged={changed} onClose={() => (selected = null)} />{/if}
{#if uploading}<UploadDialog files={uploading} dir={dir.path} existing={dir.entries.map((e) => e.name)} limit={uploadLimit} onSent={() => open(dir.path)} onClose={() => (uploading = null)} />{/if}
{#if choosingRoots}<FolderRoots {roots} {bases} onSaved={rootsSaved} onClose={() => (choosingRoots = false)} />{/if}

<style>
  .page { display: flex; flex-direction: column; gap: 16px; }
  .page-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
  h1 { margin: 0; font-size: 24px; }
  p { margin: 0; }
  .page-head p, .muted { font-size: 13px; color: var(--vl-text-muted); }
  .roots, .actions { display: flex; gap: 8px; flex-wrap: wrap; }
  .tools { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
  .search { display: flex; align-items: center; gap: 8px; flex: 1 1 220px; color: var(--vl-text-muted); }
  .search input { flex: 1; min-width: 0; }
  .sort { display: flex; align-items: center; gap: 8px; font-size: 13px; color: var(--vl-text-muted); }
  .roots .active { border-color: var(--vl-accent); color: var(--vl-accent-text); }
  .panel { padding: 16px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; gap: 12px; }
  .bar { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
  .crumbs { display: flex; align-items: center; flex-wrap: wrap; gap: 2px; min-width: 0; color: var(--vl-text-muted); }
  .crumbs button { padding: 4px 6px; border: 0; border-radius: 6px; background: none; color: var(--vl-accent-text); font: inherit; font-size: 14px; overflow-wrap: anywhere; text-align: left; cursor: pointer; }
  .crumbs button:hover { background: var(--vl-surface-hover); }
  .crumbs button[aria-current] { color: var(--vl-text); font-weight: 600; }
  .entries { list-style: none; margin: 0; padding: 0; }
  .bulk { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; padding: 10px 12px; border-radius: var(--vl-radius-lg); background: var(--vl-surface-hover); font-size: 14px; }
  .bulk-confirm { display: flex; align-items: center; gap: 8px; color: var(--vl-text-muted); }
  .bulk-confirm input { width: 80px; }
  .bulk-dest { display: flex; align-items: center; gap: 8px; flex: 1 1 260px; color: var(--vl-text-muted); }
  .bulk-dest input { flex: 1; min-width: 0; }
  .pick { width: 16px; height: 16px; margin-left: 8px; flex: none; }
  .dupes { display: flex; flex-direction: column; gap: 8px; }
  .group { padding: 8px 12px; border-radius: var(--vl-radius-lg); border: 1px solid var(--vl-border); font-size: 14px; }
  .group ul { margin: 4px 0 0; padding-left: 18px; color: var(--vl-text-muted); overflow-wrap: anywhere; }
  .entries.loading { opacity: 0.6; }
  .panel.dragging { outline: 2px dashed var(--vl-accent); outline-offset: -6px; }
  li { display: flex; align-items: center; gap: 6px; padding-right: 40px; }
  li.managed { padding-right: 0; }
  li + li { border-top: 1px solid var(--vl-border); }
  .entry { flex: 1; min-width: 0; display: grid; grid-template-columns: 20px minmax(0, 1fr) 90px 130px; align-items: center; gap: 12px; min-height: 42px; padding: 6px 8px; border: 0; border-radius: 8px; background: none; color: var(--vl-text); font: inherit; font-size: 14px; text-align: left; cursor: pointer; }
  .entry:hover:not(:disabled) { background: var(--vl-surface-hover); }
  .entry:disabled { cursor: default; }
  .icon { display: grid; color: var(--vl-text-muted); }
  .icon.folder { color: var(--vl-accent-text); }
  .name { overflow-wrap: anywhere; }
  .name small { display: block; font-size: 12px; color: var(--vl-text-muted); }
  .size, .date { font-size: 13px; color: var(--vl-text-muted); text-align: right; white-space: nowrap; }
  button:focus-visible { outline: 2px solid var(--vl-accent); outline-offset: -2px; }
  :global(.mobile-shell) .entry { grid-template-columns: 20px minmax(0, 1fr) auto; min-height: 48px; }
  :global(.mobile-shell) .date { display: none; }
  :global(.mobile-shell) .crumbs button { min-height: 36px; }
</style>
