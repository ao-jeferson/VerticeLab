<script>
  import { t } from '../../../lib/i18n.js';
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
    const containers = items.filter((i) => i.kindKey === 'cfg.services.kind.container').map((i) => i.name);
    try {
      const r = await apiPost('/api/groups', { name: group, containers });
      const failed = r.failed.length ? $t('cfg.services.failedList').replace('{apps}', r.failed.map((f) => f.container).join(', ')) : '';
      msg = `${$t('cfg.services.groupCreated').replace('{group}', $t('services.groupField')).replace('{name}', r.name).replace('{network}', r.network).replace('{count}', r.connected.length)}${failed}`;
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
      byName.set(c.name, { key: `c:${c.name}`, name: c.name, kindKey: 'cfg.services.kind.container', status: c.status, sub: c.project, route: '' });
    }
    for (const r of $routes.data?.routes ?? []) {
      const found = byName.get(r.name);
      if (found) { found.kindKey = 'cfg.services.kind.both'; found.route = r.host; }
      else byName.set(r.name, { key: `s:${r.name}`, name: r.name, kindKey: 'cfg.services.kind.address', status: r.ok ? 'online' : 'unavailable', sub: r.host, route: r.host });
    }
    const q = query.trim().toLowerCase();
    return [...byName.values()].filter((i) => !q || `${i.name} ${$t(i.kindKey)} ${i.sub ?? ''} ${i.route}`.toLowerCase().includes(q));
  })();
  $: groups = [...new Set(Object.values($prefs.groups))].sort();
  $: grouped = groups.map((g) => ({ group: g, items: items.filter((i) => $prefs.groups[i.key] === g) }));
  $: ungrouped = items.filter((i) => !$prefs.groups[i.key]);

  const STATUS_KEYS = { online: 'cfg.services.status.online', unavailable: 'cfg.services.status.unavailable', running: 'cfg.services.status.running', exited: 'cfg.services.status.exited', created: 'cfg.services.status.created', paused: 'cfg.services.status.paused', restarting: 'cfg.services.status.restarting', removing: 'cfg.services.status.removing', dead: 'cfg.services.status.dead' };
  const statusText = (status) => (STATUS_KEYS[status] ? $t(STATUS_KEYS[status]) : status);

  function applyGroup(item) {
    const g = (groupDraft[item.key] || '').trim();
    setGroup(item.key, g);
    groupDraft[item.key] = '';
  }
</script>

<div class="panel vl-glass wide">
  <div class="panel-head"><h3><Container size={16} /> {$t('services.title')}</h3></div>
  <p class="muted">{$t('services.help')} {$t('cfg.services.helpExtra')}</p>
  <label class="search"><Search size={15} /><input class="vl-input" type="search" placeholder={$t('cfg.services.search')} bind:value={query} aria-label={$t('cfg.services.search')} /></label>
  <p class="muted">{$t(items.length === 1 ? 'cfg.services.itemsOne' : 'cfg.services.itemsMany').replace('{count}', items.length).replace('{search}', query ? $t('cfg.backup.inSearch') : '')}</p>

  <div class="item-table">
    {#if platform.stack}
      <h4 class="group-title">{$t('services.platform')}</h4>
      <div class="item-row stack-row" class:hidden-item={$prefs.hidden.includes(platform.stack.key)}>
        <PlatformStack stack={platform.stack}>
          <button class="vl-btn vl-btn-sm" on:click={() => toggleHidden(platform.stack.key)}>
            {#if $prefs.hidden.includes(platform.stack.key)}<Eye size={14} /> {$t('cfg.services.show')}{:else}<EyeOff size={14} /> {$t('cfg.services.hide')}{/if}
          </button>
        </PlatformStack>
      </div>
    {/if}
    {#each [...grouped, { group: $t('grid.noGroup'), items: ungrouped }] as block}
      {#if block.items.length}
        <div class="group-head">
          <h4 class="group-title">{block.group}</h4>
          {#if block.group !== $t('grid.noGroup')}
            <button class="vl-btn vl-btn-sm" on:click={() => createGroup(block.group, block.items)}>{$t('cfg.services.createGroup').replace('{group}', block.group)}</button>
          {/if}
        </div>
        {#each block.items as item}
          <div class="item-row" class:hidden-item={$prefs.hidden.includes(item.key)}>
            <div class="item-main">
              <strong>{item.name}</strong>
              <span class="muted">{$t(item.kindKey)} · {statusText(item.status)}{item.sub ? ` · ${item.sub}` : ''}</span>
            </div>
            <div class="item-actions">
              <input class="vl-input small" placeholder={$t('services.groupField')} bind:value={groupDraft[item.key]} on:keydown={(e) => e.key === 'Enter' && applyGroup(item)} />
              <button class="vl-btn vl-btn-sm" on:click={() => applyGroup(item)}>{$t('services.group')}</button>
              <button class="vl-btn vl-btn-sm" on:click={() => toggleHidden(item.key)}>
                {#if $prefs.hidden.includes(item.key)}<Eye size={14} /> {$t('cfg.services.show')}{:else}<EyeOff size={14} /> {$t('cfg.services.hide')}{/if}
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
        <div class="group-row"><strong>{st.name}</strong> <span class="muted">{$t('cfg.services.networkLine').replace('{network}', st.network).replace('{count}', st.containers.length)}</span></div>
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
