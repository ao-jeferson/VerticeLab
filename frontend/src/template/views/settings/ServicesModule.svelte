<script>
  import { statusLabel } from '../../../lib/apps.js';
  import { Eye, EyeOff, Container, Plus, Trash2 } from 'lucide-svelte';
  import { containers, routes } from '../../../lib/live.js';
  import { prefs, toggleHidden, setGroup, addWidget, removeWidget } from '../../../lib/prefs.js';
  import { api, apiPost } from '../../../lib/api.js';
  import { onMount } from 'svelte';
  import { splitPlatform } from '../../../lib/stacks.js';
  import PlatformStack from '../../../components/PlatformStack.svelte';

  // Grupos salvos na API. Não confundir com `groups`, os nomes de grupo escolhidos neste navegador.
  let savedGroups = [];
  let msg = '';
  let msgError = false;

  async function loadGroups() {
    try { savedGroups = (await api('/api/groups')).groups; } catch { savedGroups = []; }
  }

  // Grupo: cria a rede Docker e conecta os containers do grupo a ela.
  async function createGroup(group, items) {
    msg = ''; msgError = false;
    const containers = items.filter((i) => i.kind === 'Container').map((i) => i.name);
    try {
      const r = await apiPost('/api/groups', { name: group, containers });
      const failed = r.failed.length ? ` Falharam: ${r.failed.map((f) => f.container).join(', ')}.` : '';
      msg = `Grupo ${r.name} criado na rede ${r.network} com ${r.connected.length} container(s).${failed}`;
      await loadGroups();
    } catch (e) { msg = e.message; msgError = true; }
  }

  onMount(loadGroups);

  let groupDraft = {};
  let widgetKind = 'container';
  let widgetTarget = '';

  $: platform = splitPlatform($containers.data?.containers ?? []);
  // Itens: containers dos apps (pelo nome) e serviços publicados (pelo nome do roteador).
  $: items = [
    ...platform.others.map((c) => ({ key: `c:${c.name}`, name: c.name, kind: 'Container', status: c.status, sub: c.project })),
    ...($routes.data?.routes ?? []).map((r) => ({ key: `s:${r.name}`, name: r.name, kind: 'Serviço', status: r.ok ? 'online' : 'indisponível', sub: r.host })),
  ];
  $: groups = [...new Set(Object.values($prefs.groups))].sort();
  $: grouped = groups.map((g) => ({ group: g, items: items.filter((i) => $prefs.groups[i.key] === g) }));
  $: ungrouped = items.filter((i) => !$prefs.groups[i.key]);
  $: targets = widgetKind === 'container'
    ? ($containers.data?.containers ?? []).map((c) => ({ key: c.name, label: c.name }))
    : ($routes.data?.routes ?? []).map((r) => ({ key: r.name, label: r.name }));

  function applyGroup(item) {
    const g = (groupDraft[item.key] || '').trim();
    setGroup(item.key, g);
    groupDraft[item.key] = '';
  }

  function createWidget() {
    if (!widgetTarget) return;
    const label = targets.find((t) => t.key === widgetTarget)?.label ?? widgetTarget;
    addWidget({ kind: widgetKind, target: widgetTarget, title: label });
    widgetTarget = '';
  }
</script>

<div class="panel vl-glass wide">
  <div class="panel-head"><h3><Container size={16} /> Containers e serviços</h3></div>
  <p class="muted">Oculte o que não quer ver no painel, agrupe por função e crie widgets para o Início.</p>

  <div class="item-table">
    {#if platform.stack}
      <h4 class="group-title">Plataforma</h4>
      <div class="item-row stack-row" class:hidden-item={$prefs.hidden.includes(platform.stack.key)}>
        <PlatformStack stack={platform.stack}>
          <button class="vl-btn vl-btn-sm" on:click={() => toggleHidden(platform.stack.key)}>
            {#if $prefs.hidden.includes(platform.stack.key)}<Eye size={14} /> Mostrar{:else}<EyeOff size={14} /> Ocultar{/if}
          </button>
        </PlatformStack>
      </div>
    {/if}
    {#each [...grouped, { group: 'Sem grupo', items: ungrouped }] as block}
      {#if block.items.length}
        <div class="group-head">
          <h4 class="group-title">{block.group}</h4>
          {#if block.group !== 'Sem grupo'}
            <button class="vl-btn vl-btn-sm" on:click={() => createGroup(block.group, block.items)}>Criar grupo {block.group}</button>
          {/if}
        </div>
        {#each block.items as item}
          <div class="item-row" class:hidden-item={$prefs.hidden.includes(item.key)}>
            <div class="item-main">
              <strong>{item.name}</strong>
              <span class="muted">{item.kind} · {statusLabel(item.status)}{item.sub ? ` · ${item.sub}` : ''}</span>
            </div>
            <div class="item-actions">
              <input class="vl-input small" placeholder="Grupo" bind:value={groupDraft[item.key]} on:keydown={(e) => e.key === 'Enter' && applyGroup(item)} />
              <button class="vl-btn vl-btn-sm" on:click={() => applyGroup(item)}>Agrupar</button>
              <button class="vl-btn vl-btn-sm" on:click={() => toggleHidden(item.key)}>
                {#if $prefs.hidden.includes(item.key)}<Eye size={14} /> Mostrar{:else}<EyeOff size={14} /> Ocultar{/if}
              </button>
            </div>
          </div>
        {/each}
      {/if}
    {/each}
    {#if !items.length && !platform.stack}<p class="muted">Nenhum container ou serviço encontrado.</p>{/if}
  </div>

  {#if msg}<p class={msgError ? 'msg-error' : 'msg-ok'} role="status">{msg}</p>{/if}
  {#if savedGroups.length}
    <div class="group-list">
      <h4>Grupos</h4>
      {#each savedGroups as st}
        <div class="group-row"><strong>{st.name}</strong> <span class="muted">rede {st.network} · {st.containers.length} container(s)</span></div>
      {/each}
    </div>
  {/if}

  <div class="widget-create">
    <h4>Criar widget</h4>
    <div class="widget-form">
      <select class="vl-input" bind:value={widgetKind} on:change={() => (widgetTarget = '')}>
        <option value="container">Container</option>
        <option value="service">Serviço</option>
      </select>
      <select class="vl-input" bind:value={widgetTarget}>
        <option value="">Escolha um {widgetKind === 'container' ? 'container' : 'serviço'}</option>
        {#each targets as t}<option value={t.key}>{t.label}</option>{/each}
      </select>
      <button class="vl-btn vl-btn-primary" on:click={createWidget} disabled={!widgetTarget}><Plus size={14} /> Criar widget</button>
    </div>
    {#if $prefs.widgets.length}
      <ul class="widget-list">
        {#each $prefs.widgets as w}
          <li>
            <span>{w.title} <span class="muted">({w.kind === 'container' ? 'Container' : 'Serviço'})</span></span>
            <button class="vl-btn vl-btn-ghost vl-btn-sm" on:click={() => removeWidget(w.id)}><Trash2 size={14} /> Remover</button>
          </li>
        {/each}
      </ul>
    {/if}
  </div>
</div>

<style>
  .panel { padding: 18px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; gap: 12px; }
  .wide { grid-column: 1 / -1; }
  .panel-head h3 { margin: 0; display: flex; align-items: center; gap: 8px; font-size: 15px; }
  .muted { font-size: 13px; color: var(--vl-text-muted); }
  .group-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
  .msg-ok { color: var(--vl-green); font-size: 13px; margin: 0; }
  .msg-error { color: var(--vl-red); font-size: 13px; margin: 0; }
  .group-list h4 { margin: 8px 0 4px; font-size: 13px; }
  .group-row { font-size: 13px; padding: 4px 0; }
  .group-title { margin: 8px 0 2px; font-size: 12px; text-transform: uppercase; letter-spacing: 0.05em; color: var(--vl-text-muted); }
  .item-row { display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 8px 0; border-bottom: 1px solid var(--vl-border); flex-wrap: wrap; }
  .stack-row { display: block; }
  .item-row.hidden-item { opacity: 0.5; }
  .item-main { display: flex; flex-direction: column; gap: 2px; font-size: 13.5px; }
  .item-actions { display: flex; gap: 6px; align-items: center; }
  .vl-input.small { width: 130px; }
  .widget-create { display: flex; flex-direction: column; gap: 8px; margin-top: 8px; }
  .widget-create h4 { margin: 0; font-size: 13px; }
  .widget-form { display: grid; grid-template-columns: 160px 1fr auto; gap: 8px; }
  .widget-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 6px; font-size: 13px; }
  .widget-list li { display: flex; justify-content: space-between; align-items: center; }
  @media (max-width: 900px) { .widget-form { grid-template-columns: 1fr; } }
  /* No celular e na prévia do celular, onde a largura da janela não serve de medida. */
  :global(.mobile-shell) .item-main { flex: 1 1 100%; min-width: 0; overflow-wrap: anywhere; }
  :global(.mobile-shell) .item-actions { flex: 1 1 100%; min-width: 0; }
  :global(.mobile-shell) .vl-input.small { flex: 1; width: auto; min-width: 0; }
  :global(.mobile-shell) .widget-form { grid-template-columns: minmax(0, 1fr); }
</style>
