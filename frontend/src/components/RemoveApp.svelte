<script>
  // Remove um app do Komodo e do Git. Os dados no servidor só são apagados se a pessoa marcar e digitar o nome.
  // Monte dentro de {#key name}: a confirmação pertence a um único app.
  import { Trash2 } from 'lucide-svelte';
  import { apiPost } from '../lib/api.js';
  import { me } from '../lib/live.js';
  import Loading from './Loading.svelte';

  export let name;
  export let unsaved = null; // pastas com dados só dentro do container: somem na remoção
  export let onRemoved = () => {};
  export let verb = 'Remover'; // a Loja diz Desinstalar
  export let busyElsewhere = false; // instalação em curso na mesma tela

  let open = false, wipe = false, typed = '', busy = false, error = '';
  $: ready = !wipe || typed === name;

  function cancel() { open = false; wipe = false; typed = ''; error = ''; }

  async function remove() {
    if (busy || !ready) return;
    busy = true; error = '';
    try {
      const r = await apiPost(`/api/apps/${encodeURIComponent(name)}`, { delete_data: wipe, confirm: typed }, 'DELETE');
      onRemoved(r);
    } catch (e) { error = e.message; }
    finally { busy = false; }
  }
</script>

{#if $me.data?.role === 'admin'}
  <section class="remove vl-glass" aria-labelledby="remove-title">
    <div class="head">
      <h3 id="remove-title"><Trash2 size={16} /> {verb} app</h3>
      {#if !open}<button class="vl-btn vl-btn-sm vl-btn-danger" type="button" on:click={() => (open = true)}>{verb}…</button>{/if}
    </div>
    {#if open}
      <form on:submit|preventDefault={remove}>
        <p>{verb} <strong>{name}</strong>? Os containers param e o app sai do Komodo e do repositório Git. O histórico do Git continua.</p>
        <label class="check"><input type="checkbox" bind:checked={wipe} disabled={busy} /> Apagar também os dados em <code>/srv/stacks/{name}</code></label>
        {#if wipe}
          <label class="field"><span>Os dados apagados não voltam. Digite <strong>{name}</strong> para confirmar.</span>
            <input class="vl-input" bind:value={typed} autocomplete="off" autocapitalize="none" disabled={busy} />
          </label>
        {:else if unsaved}
          <p class="error">Os dados em <code>{unsaved.join(', ')}</code> estão só dentro do container e serão perdidos. Para guardar, copie antes com os passos do aviso acima.</p>
        {:else}
          <p class="muted">Os dados ficam no servidor e voltam a ser usados se você instalar o app de novo.</p>
        {/if}
        {#if error}<p class="error" role="alert">{error}</p>{/if}
        <div class="actions">
          <button class="vl-btn vl-btn-sm vl-btn-danger" type="submit" disabled={busy || busyElsewhere || !ready}>{#if busy}<Loading inline text={verb === 'Remover' ? 'Removendo…' : 'Desinstalando…'} />{:else}{wipe ? `${verb} app e dados` : `${verb} app`}{/if}</button>
          <button class="vl-btn vl-btn-sm" type="button" disabled={busy} on:click={cancel}>Cancelar</button>
        </div>
      </form>
    {/if}
  </section>
{/if}

<style>
  .remove { padding: 16px; border-radius: 14px; display: flex; flex-direction: column; gap: 12px; }
  .head { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
  h3 { margin: 0; font-size: 15px; display: flex; align-items: center; gap: 8px; }
  form { display: flex; flex-direction: column; gap: 12px; font-size: 13px; }
  p { margin: 0; overflow-wrap: anywhere; }
  .muted { color: var(--vl-text-muted); font-size: 13px; }
  .error { color: var(--vl-red); }
  .check { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .field { display: flex; flex-direction: column; gap: 6px; }
  .actions { display: flex; gap: 8px; flex-wrap: wrap; }
</style>
