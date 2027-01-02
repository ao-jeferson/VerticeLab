<script>
  // Servidores do Komodo na Operação: só leitura e só para administrador.
  // Com um servidor só (o deste host), o componente não aparece. Se o Komodo não responder, também não aparece.
  import { onMount } from 'svelte';
  import { api } from '../lib/api.js';
  import { me } from '../lib/live.js';
  import { t, locale } from '../lib/i18n.js';

  // Na aba Sistema -> Hosts a lista aparece sempre (mesmo com um servidor
  // so, e mesmo sem resposta: vazio honesto em vez de sumir).
  export let always = false;
  let servers = [];
  let filter = 'todos';
  let loaded = false;
  let failed = false;

  onMount(load);

  async function load() {
    try {
      servers = (await api('/api/servidores/resumo')).servers ?? [];
    } catch {
      servers = [];
      failed = true;
    } finally {
      loaded = true;
    }
  }

  $: admin = $me.data?.role === 'admin';
  $: visible = filter === 'todos' ? servers : servers.filter((s) => s.id === filter);
  $: show = admin && loaded && (always || servers.length > 1);
  $: gb = (v) => (v == null ? '—' : `${v.toLocaleString($locale, { minimumFractionDigits: 1, maximumFractionDigits: 1 })} GB`);
  const pct = (v) => (v == null ? '—' : `${Math.round(v)}%`);
</script>

{#if show}
  <section class="servers-overview" aria-labelledby="servers-title">
    <div class="head">
      <h2 id="servers-title">{$t('op.servers')}</h2>
      <label>
        <span class="muted">{$t('op.filterServer')}</span>
        <select bind:value={filter}>
          <option value="todos">{$t('op.allServers').replace('{count}', servers.length)}</option>
          {#each servers as s (s.id)}
            <option value={s.id}>{s.name}{s.local ? $t('op.thisServer') : ''}</option>
          {/each}
        </select>
      </label>
    </div>
    {#if failed}
      <p class="muted" role="status">{$t('rd.hosts.unavailable')}</p>
    {:else if !servers.length}
      <p class="muted" role="status">{$t('rd.hosts.none')}</p>
    {/if}
    <ul>
      {#each visible as s (s.id)}
        <li class="vl-glass" class:offline={!s.online}>
          <strong>{s.name}{s.local ? $t('op.thisServer') : ''}</strong>
          {#if s.online}
            <span class="vl-badge vl-badge-green">{$t('op.online')}</span>
            <span>CPU {pct(s.cpu_perc)}</span>
            <span>{$t('op.memory')} {gb(s.mem_used_gb)} {$t('ov.of')} {gb(s.mem_total_gb)}</span>
          {:else}
            <span class="vl-badge vl-badge-red">{$t('ov.offline')}</span>
            <span class="muted">{$t('op.noUsageReading')}</span>
          {/if}
          <span>Containers {s.containers ? $t('op.containersRunning').replace('{running}', s.containers.running).replace('{total}', s.containers.total) : '—'}</span>
          <span>{s.apps === 1 ? $t('op.oneApp') : $t('op.manyApps').replace('{count}', s.apps)}</span>
        </li>
      {/each}
    </ul>
  </section>
{/if}

<style>
  .servers-overview { display: flex; flex-direction: column; gap: 10px; }
  .head { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }
  h2 { font-size: 16px; margin: 0; }
  label { display: flex; flex-direction: column; gap: 4px; font-size: 13px; }
  ul { list-style: none; padding: 0; margin: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 260px), 1fr)); gap: 10px; }
  li { display: flex; flex-direction: column; align-items: flex-start; gap: 6px; padding: 14px; border-radius: 10px; font-size: 13px; min-width: 0; }
  li strong { font-size: 14px; overflow-wrap: break-word; }
  li.offline { opacity: 0.9; }
  .muted { color: var(--vl-text-muted); }
</style>
