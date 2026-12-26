<script>
  // Pastas que o painel pode abrir. Ampliar o acesso pede a senha.
  import { Trash2 } from 'lucide-svelte';
  import { apiPost } from '../../lib/api.js';
  import Modal from '../Modal.svelte';
  import Loading from '../Loading.svelte';

  export let roots;
  export let bases;
  export let onSaved = () => {};
  export let onClose = () => {};

  let modal, list = [...roots], added = '', password = '', busy = false, error = '';
  $: pending = added.trim() ? [...list, added.trim()] : list;
  $: same = pending.length === roots.length && pending.every((r) => roots.includes(r));

  async function save() {
    if (busy) return;
    busy = true; error = '';
    try {
      onSaved((await apiPost('/api/files/roots', { roots: pending, password }, 'PUT')).roots);
    } catch (e) { error = e.message; password = ''; busy = false; }
  }
</script>

<Modal bind:this={modal} title="Pastas liberadas" canClose={() => !busy} {onClose}>
  <form on:submit|preventDefault={save}>
    <p>Administradores leem e alteram tudo dentro destas pastas, menos segredos, links simbólicos e dados internos da plataforma.</p>
    <ul>
      {#each list as r (r)}
        <li><span>{r}</span><button type="button" class="vl-btn vl-btn-sm" aria-label={`Retirar ${r}`} title="Retirar da lista. Nada é apagado." disabled={busy} on:click={() => (list = list.filter((x) => x !== r))}><Trash2 size={14} /></button></li>
      {:else}<li>Nenhuma pasta.</li>{/each}
    </ul>
    <label class="vl-field">Liberar outra pasta
      <input class="vl-input" placeholder="/opt/homelab/apps" autocapitalize="off" autocomplete="off" spellcheck="false" bind:value={added} disabled={busy} />
      <small>O caminho completo no servidor, dentro de {bases.join(', ')}.</small>
    </label>
    <label class="vl-field">Sua senha
      <input class="vl-input" type="password" autocomplete="current-password" bind:value={password} disabled={busy} />
    </label>
    {#if error}<p class="vl-alert vl-alert-red" role="alert">{error}</p>{/if}
    <div class="row">
      <button type="button" class="vl-btn" disabled={busy} on:click={() => modal.close()}>Cancelar</button>
      <button class="vl-btn vl-btn-primary" disabled={busy || same || !password}>{#if busy}<Loading inline />{/if} Salvar</button>
    </div>
  </form>
</Modal>

<style>
  form { display: flex; flex-direction: column; gap: 14px; font-size: 13.5px; }
  p, ul { margin: 0; }
  ul { list-style: none; padding: 0; display: flex; flex-direction: column; gap: 6px; }
  li { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
  li span { overflow-wrap: anywhere; }
  .row { display: flex; justify-content: flex-end; gap: 8px; }
</style>
