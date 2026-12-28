<script>
  import { onMount } from 'svelte';
  import { KeyRound, Eye, EyeOff, Save, Trash2, Plus } from 'lucide-svelte';
  import { api, apiPost } from '../../../lib/api.js';
  import Loading from '../../../components/Loading.svelte';

  export let onError = () => {};
  export let onInfo = () => {};

  let items = [];
  let loading = true;
  let busy = '';
  // Valor revelado (só enquanto a linha estiver aberta) e a senha digitada para revelar.
  let revealed = {};
  let passwords = {};
  let edits = {};
  let newName = '', newLabel = '', newValue = '';

  async function load() {
    try {
      items = (await api('/api/credentials')).items || [];
    } catch (e) { onError(e.message); }
    finally { loading = false; }
  }

  async function reveal(item) {
    if (!passwords[item.name]) { onError('Digite sua senha para ver o valor.'); return; }
    busy = `${item.name}:ver`;
    try {
      const r = await apiPost(`/api/credentials/${encodeURIComponent(item.name)}/reveal`, { password: passwords[item.name] });
      revealed = { ...revealed, [item.name]: r.value };
      passwords = { ...passwords, [item.name]: '' };
    } catch (e) { onError(e.message); }
    finally { busy = ''; }
  }

  function hide(name) {
    const { [name]: _, ...rest } = revealed;
    revealed = rest;
  }

  async function save(item, value) {
    busy = `${item.name}:salvar`;
    try {
      const r = await apiPost(`/api/credentials/${encodeURIComponent(item.name)}`, { value }, 'PUT');
      onInfo(value ? `${item.label} alterado.` : `${item.label} apagado. A credencial continua na lista.`);
      hide(item.name);
      edits = { ...edits, [item.name]: '' };
      await load();
    } catch (e) { onError(e.message); }
    finally { busy = ''; }
  }

  async function remove(item) {
    if (!confirm(`Apagar a credencial "${item.label}"? O valor some e não tem volta.`)) return;
    busy = `${item.name}:apagar`;
    try {
      await apiPost(`/api/credentials/${encodeURIComponent(item.name)}`, {}, 'DELETE');
      onInfo(`${item.label} apagada.`);
      await load();
    } catch (e) { onError(e.message); }
    finally { busy = ''; }
  }

  async function add() {
    if (!newName.trim() || !newValue.trim()) { onError('Informe o nome e o valor.'); return; }
    busy = 'nova';
    try {
      await apiPost(`/api/credentials/${encodeURIComponent(newName.trim())}`, { value: newValue, label: newLabel }, 'PUT');
      onInfo('Credencial salva.');
      newName = ''; newLabel = ''; newValue = '';
      await load();
    } catch (e) { onError(e.message); }
    finally { busy = ''; }
  }

  function when(item) {
    if (!item.updated_at) return 'Sem alterações registradas';
    return `Alterado em ${item.updated_at.replace('T', ' ').slice(0, 16)} por ${item.updated_by || '—'}`;
  }

  onMount(load);
</script>

<div class="panel vl-glass cred-panel">
  <div class="panel-head"><h3><KeyRound size={16} /> Chaves e credenciais</h3></div>
  <p class="muted">Chaves de API, tokens e senhas de serviços. Ninguém vê o valor sem digitar a própria senha. Os valores nunca vão para o Git nem para o registro de ações, que guarda só quem alterou e quando.</p>

  {#if loading}<Loading text="Carregando credenciais…" />{/if}

  {#each items as item (item.name)}
    <div class="cred-row">
      <div class="cred-head">
        <strong>{item.label}</strong>
        <span class="muted">{item.has_value ? 'Salvo' : 'Sem valor'}{item.custom ? ' · criada pelo painel' : ''}</span>
      </div>
      {#if item.hint}<p class="muted">{item.hint}</p>{/if}
      <p class="muted small">{when(item)}</p>

      {#if revealed[item.name] !== undefined}
        <div class="apply-row">
          <input class="vl-input" type="text" readonly value={revealed[item.name]} aria-label={`Valor de ${item.label}`} />
          <button class="vl-btn vl-btn-sm" on:click={() => hide(item.name)}><EyeOff size={14} /> Ocultar</button>
        </div>
      {:else if item.has_value}
        <div class="apply-row">
          <input class="vl-input" type="password" autocomplete="current-password" placeholder="Sua senha para ver" bind:value={passwords[item.name]} aria-label={`Senha para ver ${item.label}`} />
          <button class="vl-btn vl-btn-sm" disabled={!!busy} on:click={() => reveal(item)}><Eye size={14} /> Ver valor</button>
        </div>
      {/if}

      <div class="apply-row">
        <input class="vl-input" type="password" autocomplete="new-password" placeholder="Novo valor (vazio apaga)" bind:value={edits[item.name]} aria-label={`Novo valor de ${item.label}`} />
        <button class="vl-btn vl-btn-sm" disabled={!!busy} on:click={() => save(item, (edits[item.name] ?? '').trim())}>
          {#if busy === `${item.name}:salvar`}<Loading inline />{:else}<Save size={14} />{/if} Salvar
        </button>
        {#if item.custom}
          <button class="vl-btn vl-btn-sm" disabled={!!busy} on:click={() => remove(item)}><Trash2 size={14} /> Apagar</button>
        {/if}
      </div>
    </div>
  {/each}

  <div class="cred-row">
    <h4><Plus size={14} /> Nova credencial</h4>
    <div class="apply-row">
      <input class="vl-input" type="text" autocomplete="off" placeholder="nome_tecnico (letras, números e _)" bind:value={newName} aria-label="Nome da credencial" />
      <input class="vl-input" type="text" autocomplete="off" placeholder="Rótulo (opcional)" bind:value={newLabel} aria-label="Rótulo da credencial" />
    </div>
    <div class="apply-row">
      <input class="vl-input" type="password" autocomplete="new-password" placeholder="Valor" bind:value={newValue} aria-label="Valor da credencial" />
      <button class="vl-btn vl-btn-primary vl-btn-sm" disabled={!!busy} on:click={add}>Adicionar</button>
    </div>
  </div>
</div>

<style>
  .panel { padding: 18px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; gap: 12px; }
  .panel-head h3 { display: flex; align-items: center; gap: 8px; margin: 0; font-size: 15px; }
  .muted { color: var(--vl-text-muted); font-size: 13px; margin: 0; }
  .small { font-size: 12px; }
  .cred-row { display: flex; flex-direction: column; gap: 8px; padding-top: 10px; border-top: 1px solid var(--vl-border, rgba(127,127,127,.25)); }
  .cred-row h4 { display: flex; align-items: center; gap: 6px; margin: 0; font-size: 13px; }
  .cred-head { display: flex; gap: 10px; align-items: baseline; flex-wrap: wrap; }
  .apply-row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
  .apply-row .vl-input { flex: 1 1 220px; min-width: 0; }
</style>
