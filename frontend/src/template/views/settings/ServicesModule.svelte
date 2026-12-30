<script>
  import { t } from '../../../lib/i18n.js';
  import { statusLabel } from '../../../lib/apps.js';
  import { Eye, EyeOff, Container, Search } from 'lucide-svelte';
  import { containers, routes } from '../../../lib/live.js';
  import { prefs, toggleHidden, setGroup } from '../../../lib/prefs.js';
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
      msg = `${$t('services.groupField')} ${r.name} criado na rede ${r.network} com ${r.connected.length} container(s).${failed}`;
      await loadGroups();
    } catch (e) { msg = e.message; msgError = true; }
  }

  onMount(loadGroups);

  let groupDraft = {};

  $: platform = splitPlatform($containers.data?.containers ?? []);
  // Um app, uma linha: container e endereço publicado do mesmo nome viram um item só.
  let query = '';
  $: items = (() => {
    const byName = new Map();
    for (const c of platform.others) {
      byName.set(c.name, { key: `c:${c.name}`, name: c.name, kind: 'Container', status: c.status, sub: c.project, route: '' });
    }
    for (const r of $routes.data?.routes ?? []) {
      const found = byName.get(r.name);
      if (found) { found.kind = 'Container e endereço'; found.route = r.host; }
      else byName.set(r.name, { key: `s:${r.name}`, name: r.name, kind: 'Endereço publicado', status: r.ok ? 'online' : 'indisponível', sub: r.host, route: r.host });
    }
    const q = query.trim().toLowerCase();
    return [...byName.values()].filter((i) => !q || `${i.name} ${i.kind} ${i.sub ?? ''} ${i.route}`.toLowerCase().includes(q));
  })();
  $: groups = [...new Set(Object.values($prefs.groups))].sort();
  $: grouped = groups.map((g) => ({ group: g, items: items.filter((i) => $prefs.groups[i.key] === g) }));
  $: ungrouped = items.filter((i) => !$prefs.groups[i.key]);

  function applyGroup(item) {
    const g = (groupDraft[item.key] || '').trim();
    setGroup(item.key, g);
    groupDraft[item.key] = '';
  }
</script>

<div class="panel vl-glass wide">
  <div class="panel-head"><h3><Container size={16} /> {$t('services.title')}</h3></div>
  <p class="muted">{$t('services.help')} Cada app aparece uma vez só, mesmo tendo container e endereço publicado. Ocultar e agrupar salvam na hora, sem botão Salvar.</p>
  <label class="search"><Search size={15} /><input class="vl-input" type="search" placeholder="Buscar app ou serviço" bind:value={query} aria-label="Buscar app ou serviço" /></label>
  <p class="muted">{items.length} {items.length === 1 ? 'item' : 'itens'}{query ? ' na busca' : ''}.</p>

  <div class="item-table">
    {#if platform.stack}
      <h4 class="group-title">{$t('services.platform')}</h4>
      <div class="item-row stack-row" class:hidden-item={$prefs.hidden.includes(platform.stack.key)}>
        <PlatformStack stack={platform.stack}>
          <button class="vl-btn vl-btn-sm" on:click={() => toggleHidden(platform.stack.key)}>
            {#if $prefs.hidden.includes(platform.stack.key)}<Eye size={14} /> Mostrar{:else}<EyeOff size={14} /> Ocultar{/if}
          </button>
        </PlatformStack>
      </div>
    {/if}
    {#each [...grouped, { group: $t('grid.noGroup'), items: ungrouped }] as block}
      {#if block.items.length}
        <div class="group-head">
          <h4 class="group-title">{block.group}</h4>
          {#if block.group !== $t('grid.noGroup')}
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
              <input class="vl-input small" placeholder={$t('services.groupField')} bind:value={groupDraft[item.key]} on:keydown={(e) => e.key === 'Enter' && applyGroup(item)} />
              <button class="vl-btn vl-btn-sm" on:click={() => applyGroup(item)}>{$t('services.group')}</button>
              <button class="vl-btn vl-btn-sm" on:click={() => toggleHidden(item.key)}>
                {#if $prefs.hidden.includes(item.key)}<Eye size={14} /> Mostrar{:else}<EyeOff size={14} /> Ocultar{/if}
              </button>
            </div>
          </div>
        {/each}
      {/if}
    {/each}
    {#if !items.length && !platform.stack}<p class="muted">{$t('services.none')}</p>{/if}
  </div>

  {#if msg}<p class={msgError ? 'msg-error' : 'msg-ok'} role="status">{msg}</p>{/if}
  {#if savedGroups.length}
    <div class="group-list">
      <h4>{$t('services.groups')}</h4>
      {#each savedGroups as st}
        <div class="group-row"><strong>{st.name}</strong> <span class="muted">rede {st.network} · {st.containers.length} container(s)</span></div>
      {/each}
    </div>
  {/if}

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
  .item-main { display: flex; flex-direction: column; gap: 2px; font-size: 14px; }
  .item-actions { display: flex; gap: 6px; align-items: center; }
  .vl-input.small { width: 130px; }
  .search { display: flex; align-items: center; gap: 8px; } .search .vl-input { flex: 1; min-width: 0; }
  /* No celular e na prévia do celular, onde a largura da janela não serve de medida. */
  :global(.mobile-shell) .item-main { flex: 1 1 100%; min-width: 0; overflow-wrap: anywhere; }
  :global(.mobile-shell) .item-actions { flex: 1 1 100%; min-width: 0; }
  :global(.mobile-shell) .vl-input.small { flex: 1; width: auto; min-width: 0; }
</style>
