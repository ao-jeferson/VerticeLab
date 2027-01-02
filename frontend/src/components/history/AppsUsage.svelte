<script>
  // Comparação dos apps no período. O cabeçalho ordena, e a linha abre os gráficos do app.
  import { onDestroy } from 'svelte';
  import { t } from '../../lib/i18n.js';
  import { ArrowDown, LayoutGrid } from 'lucide-svelte';
  import { api } from '../../lib/api.js';
  import { formatBytes } from '../../lib/format.js';
  import { containers, installedApps } from '../../lib/live.js';
  import { percent, periodic } from '../../lib/metrics.js';
  import { openAppPanel } from '../../template/store.js';
  import { PAGE_SIZES, pageSize } from '../../lib/page-size.js';
  import Loading from '../Loading.svelte';
  import PageSize from '../PageSize.svelte';
  import Collapsible from '../Collapsible.svelte';
  import { countBadge } from '../../lib/collapse.js';

  export let period;

  const COLUMNS = [
    { id: 'cpu', labelKey: 'hi.cpu', value: (a) => a.cpu?.avg, main: (a) => percent(a.cpu.avg), more: (a) => $t('hi.peak').replace('{value}', percent(a.cpu.max)) },
    { id: 'memory', labelKey: 'hi.memory', value: (a) => a.memory?.avg, main: (a) => formatBytes(a.memory.avg), more: (a) => $t('hi.peak').replace('{value}', formatBytes(a.memory.max)) },
    { id: 'net', labelKey: 'hi.traffic', value: (a) => (a.rx ? a.rx.total + a.tx.total : undefined), main: (a) => formatBytes(a.rx.total + a.tx.total), more: (a) => `↓ ${formatBytes(a.rx.total)} ↑ ${formatBytes(a.tx.total)}` },
  ];
  let sort = 'memory';
  let size = pageSize('consumo', 10);

  const metrics = periodic((wanted) => api(`/api/metrics/apps?period=${wanted}`));
  onDestroy(metrics.stop);
  $: metrics.load(period);
  $: ({ data, loaded, error } = $metrics);
  $: column = COLUMNS.find((c) => c.id === sort);
  $: rows = [...(data?.apps ?? [])].sort((a, b) => (column.value(b) ?? -1) - (column.value(a) ?? -1));
  $: top = Math.max(1e-9, ...rows.map((r) => column.value(r) ?? 0));
  $: installed = $installedApps.data ?? [];
  // Sem a lista do Docker, não dá para dizer que um app saiu.
  $: listed = $containers.data && !$containers.data.error;
  $: find = (id) => installed.find((a) => a.id === id && a.containers.length);
</script>

<section class="card vl-glass" class:stale={data && loaded !== period}>
  <Collapsible id="historico-consumo" title={$t('hi.usageByApp')} badge={countBadge(rows.length)} hint={$t('hi.usageHint')}>
    <LayoutGrid size={16} slot="icon" />
  {#if error}<p class="error" role="alert">{error}</p>{/if}
  {#if rows.length}
    <table>
      <thead>
        <tr>
          <th>App</th>
          {#each COLUMNS as c (c.id)}
            <th aria-sort={sort === c.id ? 'descending' : 'none'}><button type="button" class:active={sort === c.id} on:click={() => (sort = c.id)}>{$t(c.labelKey)}{#if sort === c.id}<ArrowDown size={12} />{/if}</button></th>
          {/each}
        </tr>
      </thead>
      <tbody>
        {#each size ? rows.slice(0, size) : rows as r (r.app)}
          {@const app = find(r.app)}
          <tr>
            <td class="name">
              {#if app}<button type="button" on:click={() => openAppPanel(app, 'graficos')}>{app.name}</button>{:else}{r.app}{#if listed}<small>{$t('hi.removed')}</small>{/if}{/if}
              <span class="bar"><span style="width: {(100 * (column.value(r) ?? 0)) / top}%"></span></span>
            </td>
            {#each COLUMNS as c (c.id)}
              <td>{#if c.value(r) === undefined}<span title={$t('hi.noTrafficSplit')}>—</span>{:else}{c.main(r)}<small>{c.more(r)}</small>{/if}</td>
            {/each}
          </tr>
        {/each}
      </tbody>
    </table>
    {#if rows.length > PAGE_SIZES[0]}<div class="more"><PageSize list="consumo" bind:value={size} /> <span>{$t('hi.ofApps').replace('{count}', rows.length)}</span></div>{/if}
  {:else if data}
    <p>{$t('hi.firstReadings')}</p>
  {:else if !error}
    <Loading text={$t('hi.readingUsage')} />
  {/if}
  </Collapsible>
</section>

<style>
  .card { display: flex; flex-direction: column; gap: 12px; min-width: 0; padding: 16px; border-radius: var(--vl-radius-lg); }
  .stale { opacity: 0.55; }
  h2 { display: flex; align-items: center; gap: 8px; margin: 0; font-size: 15px; }
  p { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  .error { color: var(--vl-red); }
  table { width: 100%; border-collapse: collapse; font-size: 13px; font-variant-numeric: tabular-nums; }
  th, td { padding: 8px 6px; text-align: right; vertical-align: top; }
  th:first-child, td:first-child { padding-left: 0; text-align: left; }
  th { font-size: 12px; font-weight: 500; color: var(--vl-text-muted); }
  tbody tr { border-top: 1px solid var(--vl-border); }
  th button, .name button { padding: 0; border: 0; background: none; color: inherit; font: inherit; cursor: pointer; }
  th button { display: inline-flex; align-items: center; gap: 4px; }
  th button.active { color: var(--vl-text); font-weight: 600; }
  .name { width: 34%; overflow-wrap: anywhere; }
  .name button { font-weight: 600; text-align: left; }
  .name button:hover, th button:hover { text-decoration: underline; }
  td:not(.name) { white-space: nowrap; }
  small { display: block; font-size: 12px; color: var(--vl-text-muted); }
  .bar { display: block; height: 4px; margin-top: 6px; border-radius: 2px; background: var(--vl-border); }
  .bar span { display: block; height: 100%; border-radius: 2px; background: var(--vl-blue); }
  /* No celular o pico e a divisão do tráfego ficam nos gráficos do app. */
  :global(.mobile-shell) td:not(.name) small { display: none; }
  .more { align-self: center; display: flex; align-items: center; gap: 8px; font-size: 13px; color: var(--vl-text-muted); }
</style>
