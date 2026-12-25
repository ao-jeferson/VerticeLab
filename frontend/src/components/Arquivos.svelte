<script>
  // Navegador somente leitura da raiz exposta por /api/files (/srv/stacks no host, pasta de dados). Edição fica no painel anterior.
  import { api } from '../lib/api.js';

  let dir = '', entries = [], file = null, loading = true, error = '';

  async function go(p) {
    loading = true; error = ''; file = null;
    try {
      const d = await api('/api/files?path=' + encodeURIComponent(p));
      if (d.type === 'file') { file = d; }
      else { dir = d.path === '.' ? '' : d.path; entries = d.entries || []; }
    } catch (e) {
      error = 'Caminho indisponível ou fora da raiz permitida.';
    } finally { loading = false; }
  }

  function enter(e) { go(dir ? `${dir}/${e.name}` : e.name); }
  function crumb(i) { go(dir.split('/').filter(Boolean).slice(0, i + 1).join('/')); }
  $: crumbs = dir.split('/').filter(Boolean);

  go('');
</script>

<section class="panel files" aria-labelledby="files-title">
  <div class="section-head">
    <h2 id="files-title">Arquivos</h2>
    <span class="muted small">somente leitura · raiz exposta pela API</span>
  </div>

  <nav class="crumbs" aria-label="Caminho">
    <button class="crumb" on:click={() => go('')}>raiz</button>
    {#each crumbs as c, i}
      <span aria-hidden="true">/</span><button class="crumb" on:click={() => crumb(i)}>{c}</button>
    {/each}
  </nav>

  {#if loading}<p class="muted" aria-live="polite">Carregando…</p>{/if}
  {#if error}<div class="alert" role="alert">{error}</div>{/if}

  {#if file}
    <p><button class="btn secondary" on:click={() => go(dir)}>← Voltar à pasta</button> <strong>{file.name}</strong></p>
    <pre class="file-view">{file.content}</pre>
    {#if file.content.length >= 20000}<p class="muted small">Mostrando só os primeiros 20 000 caracteres.</p>{/if}
  {:else if !loading && !error}
    {#if entries.length}
      <ul class="entries">
        {#each entries as e}
          <li>
            {#if e.is_dir}
              <button class="entry" on:click={() => enter(e)}><span aria-hidden="true">▸</span> {e.name}/</button>
            {:else}
              <button class="entry" on:click={() => enter(e)}><span aria-hidden="true">·</span> {e.name} <span class="muted small">{e.size} B</span></button>
            {/if}
          </li>
        {/each}
      </ul>
    {:else}
      <p class="muted">Pasta vazia.</p>
    {/if}
  {/if}
</section>

<style>
  .crumbs { display: flex; flex-wrap: wrap; gap: .3rem; align-items: center; margin: .6rem 0; font-size: .9rem; }
  .crumb { background: none; border: 0; color: var(--vl-accent-text); cursor: pointer; padding: .1rem .2rem; font: inherit; }
  .entries { list-style: none; margin: 0; padding: 0; display: grid; gap: .2rem; }
  .entry { width: 100%; text-align: left; background: none; border: 1px solid transparent; border-radius: 8px; padding: .45rem .6rem; cursor: pointer; color: var(--vl-text); font: inherit; }
  .entry:hover { border-color: var(--vl-border); background: var(--vl-surface-muted); }
  .file-view { white-space: pre-wrap; word-break: break-word; font-size: .82rem; max-height: 60vh; overflow: auto; padding: .8rem; border-radius: 10px; background: var(--vl-surface-muted); }
</style>
