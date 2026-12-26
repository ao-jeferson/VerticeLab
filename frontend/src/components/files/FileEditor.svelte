<script>
  // Editor de texto do arquivo em $fileDraft. Avisa antes de descartar e antes de gravar por cima de outra mudança.
  import { onMount } from 'svelte';
  import { Download, Save } from 'lucide-svelte';
  import { api, apiPost } from '../../lib/api.js';
  import { baseName, downloadUrl, fromEditor, toEditor, usesCrlf } from '../../lib/files.js';
  import { fileDraft } from '../../template/store.js';
  import Modal from '../Modal.svelte';
  import Loading from '../Loading.svelte';

  export let onSaved = () => {};

  const path = $fileDraft.path;
  let modal, error = '', info = '', busy = false, changed = false, discarding = false;

  $: ready = $fileDraft?.content !== undefined;
  $: dirty = ready && $fileDraft.content !== $fileDraft.original;

  async function load() {
    error = ''; info = ''; changed = false;
    fileDraft.set({ path });
    try {
      const file = await api(`/api/files/content?path=${encodeURIComponent(path)}`);
      const content = toEditor(file.content);
      if ($fileDraft?.path === path) fileDraft.set({ path, content, original: content, crlf: usesCrlf(file.content), version: file.version });
    } catch (e) { error = e.message; }
  }

  async function save(force = false) {
    if (busy || !dirty) return;
    busy = true; error = ''; info = '';
    const { content, crlf, version } = $fileDraft;
    try {
      const saved = await apiPost('/api/files/content', { path, content: fromEditor(content, crlf), version: force ? null : version }, 'PUT');
      changed = false;
      if ($fileDraft?.path === path) fileDraft.update((d) => ({ ...d, original: content, version: saved.version }));
      info = 'Arquivo salvo. Alguns apps só leem a mudança depois de reiniciar.';
      onSaved();
    } catch (e) {
      if (e.code === 'changed') changed = true;
      else error = e.message;
    } finally { busy = false; }
  }

  function canClose() {
    if (busy) return false;
    if (dirty) { discarding = true; return false; }
    return true;
  }

  function discard() {
    fileDraft.update((d) => ({ ...d, content: d.original }));
    dirty = false;
    modal.close();
  }

  function keydown(e) {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') { e.preventDefault(); save(); }
  }

  onMount(() => { if (!ready) load(); });
</script>

<svelte:window on:keydown={keydown} on:beforeunload={(e) => { if (dirty) e.preventDefault(); }} />

<Modal bind:this={modal} title={baseName(path)} wide {canClose} onClose={() => fileDraft.set(null)}>
  <div class="editor">
    <p class="path">{path}</p>
    {#if ready}
      <textarea class="vl-input" aria-label={`Conteúdo de ${baseName(path)}`} spellcheck="false" autocapitalize="off" autocomplete="off" wrap="off" readonly={busy} bind:value={$fileDraft.content} on:input={() => { info = ''; discarding = false; }}></textarea>
    {:else if !error}
      <Loading text="Abrindo o arquivo…" />
    {/if}

    {#if error}<p class="vl-alert vl-alert-red" role="alert">{error}</p>{/if}
    {#if info}<p class="vl-alert vl-alert-green" role="status">{info}</p>{/if}
    {#if changed}
      <div class="vl-alert vl-alert-amber" role="alert">
        <p>O arquivo mudou no servidor depois que você abriu. Salvar agora apaga essa outra mudança.</p>
        <div class="row">
          <button type="button" class="vl-btn vl-btn-sm" disabled={busy} on:click={load}>Descartar a minha e recarregar</button>
          <button type="button" class="vl-btn vl-btn-sm vl-btn-danger" disabled={busy} on:click={() => save(true)}>Salvar por cima</button>
        </div>
      </div>
    {/if}
    {#if discarding && dirty}
      <div class="vl-alert vl-alert-amber" role="alert">
        <p>Há alterações não salvas.</p>
        <div class="row">
          <button type="button" class="vl-btn vl-btn-sm" on:click={() => (discarding = false)}>Continuar editando</button>
          <button type="button" class="vl-btn vl-btn-sm vl-btn-danger" on:click={discard}>Descartar e fechar</button>
        </div>
      </div>
    {/if}

    <div class="row end">
      {#if dirty}<span class="muted">Alterações não salvas</span>{/if}
      {#if error && !ready}<a class="vl-btn" href={downloadUrl(path)} download={baseName(path)}><Download size={14} /> Baixar</a>{/if}
      <button type="button" class="vl-btn" on:click={() => modal.close()}>Fechar</button>
      {#if ready}<button type="button" class="vl-btn vl-btn-primary" disabled={busy || !dirty} on:click={() => save()}>{#if busy}<Loading inline />{:else}<Save size={14} />{/if} Salvar</button>{/if}
    </div>
  </div>
</Modal>

<style>
  .editor { display: flex; flex-direction: column; gap: 12px; }
  p { margin: 0; }
  .path { font-size: 12.5px; color: var(--vl-text-muted); overflow-wrap: anywhere; }
  textarea { height: 58vh; height: 58dvh; resize: vertical; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; line-height: 1.5; tab-size: 4; white-space: pre; }
  .row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .vl-alert .row { margin-top: 8px; }
  .end { justify-content: flex-end; }
  a { text-decoration: none; }
  .muted { font-size: 12.5px; color: var(--vl-text-muted); margin-right: auto; }
</style>
