<script>
  import { onMount } from 'svelte';
  import { locale } from '../../../lib/i18n.js';
  import { FolderTree } from 'lucide-svelte';
  import { api, apiPost } from '../../../lib/api.js';
  import Loading from '../../../components/Loading.svelte';
  import PasswordDialog from '../../../components/PasswordDialog.svelte';
  import SortHeader from '../../../components/SortHeader.svelte';
  import { sortRows } from '../../../lib/sort.js';

  // Pastas: ordenadas por nome, por padrão. Datas e tamanhos começam do maior/mais recente.
  const FOLDER_KINDS = { name: 'text', owner: 'text', perms: 'text', modified: 'date', size: 'number' };
  let folderSort = { key: 'name', dir: 'asc' };

  export let onDone = () => {};

  let data = null, failed = false;
  let pending = null, busy = false, error = '', message = '';

  const size = (bytes) => bytes == null ? '—'
    : bytes >= 1e9 ? `${(bytes / 1e9).toLocaleString($locale, { maximumFractionDigits: 1 })} GB`
    : `${Math.round(bytes / 1e6)} MB`;
  const when = (sec) => sec ? new Date(sec * 1000).toLocaleString($locale) : '—';

  async function load() {
    failed = false;
    try { data = await api('/api/host/storage'); } catch { failed = true; }
  }

  async function move(password) {
    busy = true; error = '';
    try {
      message = (await apiPost('/api/host/unify/apply', { password, path: pending.path })).message;
      pending = null;
      await load();
      onDone();
    } catch (e) { error = e.message; }
    finally { busy = false; }
  }

  $: folders = sortRows(data?.folders ?? [], folderSort, FOLDER_KINDS);

  onMount(load);
</script>

<div class="panel vl-glass">
  <div class="panel-head"><h3><FolderTree size={16} /> Pastas dos apps e discos</h3></div>
  {#if failed}
    <p class="msg-error" role="alert">Não foi possível ler as pastas do servidor.</p>
    <div><button class="vl-btn" on:click={load}>Tentar de novo</button></div>
  {:else if !data}
    <Loading inline text="Lendo as pastas…" />
  {:else}
    <h4>Metadados em /srv/stacks</h4>
    {#if !data.folders.length}
      <p class="muted">Nenhuma pasta de app ainda.</p>
    {:else}
      <table>
        <thead><tr>
          <SortHeader label="Pasta" key="name" sort={folderSort} onSort={(n) => (folderSort = n)} />
          <SortHeader label="Dono" key="owner" sort={folderSort} onSort={(n) => (folderSort = n)} />
          <SortHeader label="Permissões" key="perms" sort={folderSort} onSort={(n) => (folderSort = n)} />
          <SortHeader label="Modificada" key="modified" first="desc" sort={folderSort} onSort={(n) => (folderSort = n)} />
          <SortHeader label="Tamanho" key="size" first="desc" sort={folderSort} onSort={(n) => (folderSort = n)} />
        </tr></thead>
        <tbody>
          {#each folders as f (f.name)}
            <tr><td>{f.name}</td><td>{f.owner}</td><td>{f.perms}</td><td>{when(f.modified)}</td><td>{size(f.size)}</td></tr>
          {/each}
        </tbody>
      </table>
    {/if}

    <h4>Unificar discos</h4>
    {#if data.unify.error}
      <p class="muted">{data.unify.error}</p>
    {:else if !data.unify.items.length}
      <p class="muted">Todas as pastas de app já estão no disco de /srv/stacks.</p>
    {:else}
      <p class="muted">Estas pastas estão em outro disco. Mover para {data.unify.target} exige pré-visualização e senha. Um app rodando com a pasta bloqueia o movimento.</p>
      <ul>
        {#each data.unify.items as item (item.path)}
          <li>
            <div class="text"><strong>{item.path}</strong><span class="muted">vai para {item.target} · apps: {item.apps.join(', ') || '—'}</span></div>
            {#if item.busy}
              <span class="muted">Parado: pare o app antes</span>
            {:else}
              <button class="vl-btn vl-btn-sm" on:click={() => { pending = item; error = ''; message = ''; }}>Mover</button>
            {/if}
          </li>
        {/each}
      </ul>
    {/if}
    {#if message}<p class="msg-ok" role="status">{message}</p>{/if}
  {/if}
</div>

{#if pending}
  <PasswordDialog
    title="Mover pasta para /srv/stacks"
    text={`Move ${pending.path} para ${pending.target}. Não há como desfazer pelo painel. Os apps que usam a pasta precisam apontar para o novo caminho antes de voltar.`}
    button="Mover agora" {busy} {error} onConfirm={move} onCancel={() => (pending = null)} />
{/if}

<style>
  .panel { padding: 18px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; gap: 12px; }
  .panel-head h3 { margin: 0; display: flex; align-items: center; gap: 8px; font-size: 15px; }
  h4 { margin: 8px 0 0; font-size: 13px; }
  p { margin: 0; font-size: 14px; }
  .muted { color: var(--vl-text-muted); }
  .msg-error { color: var(--vl-red); }
  .msg-ok { color: var(--vl-green); }
  table { width: 100%; border-collapse: collapse; font-size: 12px; }
  th, td { text-align: left; padding: 4px 6px; border-bottom: 1px solid var(--vl-border, #0002); }
  ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 10px; font-size: 13px; }
  li { display: flex; justify-content: space-between; align-items: center; gap: 12px; }
  .text { display: flex; flex-direction: column; gap: 2px; }
</style>
