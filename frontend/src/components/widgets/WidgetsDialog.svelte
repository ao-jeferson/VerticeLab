<script>
  // Adiciona, ordena e remove os widgets do Início. Com city, só troca a cidade daquele widget.
  import { ArrowDown, ArrowUp, CloudSun, Container, Folder, StickyNote, Trash2 } from 'lucide-svelte';
  import Modal from '../Modal.svelte';
  import CityPicker from './CityPicker.svelte';
  import { apiPost } from '../../lib/api.js';
  import { containers, routes, widgets } from '../../lib/live.js';
  import { noteText } from '../../lib/notes.js';
  export let city = null;
  export let onClose = () => {};

  let adding = '';
  let target = '';
  let groupName = '';
  let removing = null;
  let busy = false;
  let error = '';
  // A leitura periódica zera data quando falha: a lista continua na tela.
  let list = [];
  $: if ($widgets.data) list = $widgets.data.widgets;
  $: full = list.length >= ($widgets.data?.max_items ?? Infinity);
  $: groups = [
    ['container', 'Containers', $containers.data?.containers ?? []],
    ['service', 'Serviços', $routes.data?.routes ?? []],
  ];

  const ADD = [['weather', 'Tempo', CloudSun], ['notes', 'Bloco de notas', StickyNote], ['status', 'Container ou serviço', Container], ['group', 'Grupo', Folder]];
  const label = (w) => (w.kind === 'weather' ? `Tempo em ${w.place.name}` : w.title || 'Bloco de notas');
  const icon = (w) => ADD.find(([kind]) => kind === w.kind)?.[2] ?? Container;

  async function run(action) {
    busy = true; error = '';
    try {
      await action();
      await widgets.refresh();
      return true;
    } catch (e) { error = e.message; return false; } finally { busy = false; }
  }

  async function add(body) {
    if (await run(() => apiPost('/api/widgets', body))) { adding = ''; target = ''; groupName = ''; }
  }

  async function changeCity(place) {
    if (await run(() => apiPost(`/api/widgets/${city}/place`, place, 'PUT'))) onClose();
  }

  function choose(kind) {
    error = '';
    if (kind === 'notes') return add({ kind });
    adding = adding === kind ? '' : kind;
  }

  // Um container está em no máximo um grupo: escolher outro grupo tira ele do anterior.
  const groupOf = (id) => list.find((g) => g.kind === 'group' && g.members.includes(id))?.id ?? '';
  const setGroup = (w, group) => run(() => apiPost(`/api/widgets/${w.id}/group`, { group: group || null }, 'PUT'));

  function move(index, step) {
    const ids = list.map((w) => w.id);
    [ids[index], ids[index + step]] = [ids[index + step], ids[index]];
    return run(() => apiPost('/api/widgets/order', { ids }, 'PUT'));
  }

  async function remove(w) {
    // Só a nota com texto pede confirmação: o resto se recria em um toque.
    if (w.kind === 'notes' && noteText(w).trim() && removing !== w.id) { removing = w.id; return; }
    if (await run(() => apiPost(`/api/widgets/${w.id}`, {}, 'DELETE'))) removing = null;
  }
</script>

{#if city}
  <Modal title="Trocar de cidade" {onClose}>
    <CityPicker onPick={changeCity} {busy} />
    {#if error}<p class="error" role="alert">{error}</p>{/if}
  </Modal>
{:else}
  <Modal title="Widgets do Início" {onClose}>
    <div class="body">
      <h3>Adicionar</h3>
      <div class="add">
        {#each ADD as [kind, name, Icon]}
          <button type="button" class="vl-btn" disabled={busy || full} aria-expanded={kind === 'notes' ? undefined : adding === kind} on:click={() => choose(kind)}><Icon size={16} /> {name}</button>
        {/each}
      </div>
      {#if full}<p>Você chegou ao limite de {list.length} widgets. Remova um para adicionar outro.</p>{/if}
      {#if adding === 'group'}
        <form on:submit|preventDefault={() => add({ kind: 'group', title: groupName })}>
          <input class="vl-input" aria-label="Nome do grupo" maxlength="60" placeholder="Ex.: Servidor, Casa, Trabalho" bind:value={groupName} />
          <button class="vl-btn vl-btn-primary" disabled={busy || !groupName.trim()}>Criar grupo</button>
        </form>
      {:else if adding === 'weather'}
        <div><CityPicker onPick={(place) => add({ kind: 'weather', place })} {busy} /></div>
      {:else if adding === 'status'}
        <form on:submit|preventDefault={() => add({ kind: target.slice(0, target.indexOf(':')), target: target.slice(target.indexOf(':') + 1) })}>
          <select class="vl-input" aria-label="Container ou serviço" bind:value={target}>
            <option value="">Escolha um container ou serviço</option>
            {#each groups as [kind, name, items]}
              {#if items.length}<optgroup label={name}>{#each items as i}<option value={`${kind}:${i.name}`}>{i.name}</option>{/each}</optgroup>{/if}
            {/each}
          </select>
          <button class="vl-btn vl-btn-primary" disabled={busy || !target}>Adicionar</button>
        </form>
      {/if}
      {#if error}<p class="error" role="alert">{error}</p>{/if}

      <h3>No seu Início</h3>
      <ul>
        {#each list as w, i (w.id)}
          <li>
            <svelte:component this={icon(w)} size={16} />
            <span>{label(w)}</span>
            {#if w.kind === 'container' || w.kind === 'service'}
              <select class="vl-input" aria-label={`Grupo de ${label(w)}`} value={groupOf(w.id)} disabled={busy} on:change={(e) => setGroup(w, e.currentTarget.value)}>
                <option value="">Sem grupo</option>
                {#each list.filter((g) => g.kind === 'group') as g (g.id)}<option value={g.id}>{g.title}</option>{/each}
              </select>
            {/if}
            <button type="button" class="vl-icon-btn" aria-label={`Subir ${label(w)}`} disabled={busy || i === 0} on:click={() => move(i, -1)}><ArrowUp size={16} /></button>
            <button type="button" class="vl-icon-btn" aria-label={`Descer ${label(w)}`} disabled={busy || i === list.length - 1} on:click={() => move(i, 1)}><ArrowDown size={16} /></button>
            <button type="button" class="vl-icon-btn" aria-label={`Remover ${label(w)}`} disabled={busy} on:click={() => remove(w)}><Trash2 size={16} /></button>
            {#if removing === w.id}
              <div class="confirm" role="alert">
                <span>O texto desta nota será apagado e não volta.</span>
                <button type="button" class="vl-btn vl-btn-sm vl-btn-danger" disabled={busy} on:click={() => remove(w)}>Apagar a nota</button>
                <button type="button" class="vl-btn vl-btn-sm" on:click={() => (removing = null)}>Cancelar</button>
              </div>
            {/if}
          </li>
        {:else}
          <li><p>Nenhum widget ainda.</p></li>
        {/each}
      </ul>
      <p>Os widgets e as notas são só da sua conta e aparecem em todos os seus aparelhos.</p>
    </div>
  </Modal>
{/if}

<style>
  .body { display: flex; flex-direction: column; gap: 12px; }
  h3 { margin: 0; font-size: 13px; font-weight: 600; }
  p { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  .error { color: var(--vl-red); }
  .add { display: flex; flex-wrap: wrap; gap: 8px; }
  form { display: flex; flex-wrap: wrap; gap: 8px; }
  form select, form input { flex: 1 1 220px; width: auto; min-width: 0; }
  ul { display: flex; flex-direction: column; margin: 0; padding: 0; list-style: none; }
  li { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; padding: 8px 0; border-bottom: 1px solid var(--vl-border); font-size: 14px; }
  li > span { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  li select { flex: 0 1 180px; width: auto; min-width: 0; }
  li button:disabled { opacity: 0.4; cursor: not-allowed; }
  .confirm { display: flex; flex: 1 1 100%; flex-wrap: wrap; align-items: center; gap: 8px; color: var(--vl-red); }
  .confirm span { flex: 1 1 200px; }
</style>
