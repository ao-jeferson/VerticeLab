<script>
  // Processador, memória e rede do app em 24 horas e 7 dias.
  import { onDestroy } from 'svelte';
  import { api } from '../../lib/api.js';
  import { formatBytes } from '../../lib/format.js';
  import { percent, periodic, rate, stats } from '../../lib/metrics.js';
  import RangeToggle from '../history/RangeToggle.svelte';
  import Stats from '../history/Stats.svelte';
  import TimeChart from '../history/TimeChart.svelte';
  import Loading from '../Loading.svelte';
  import { locale, t } from '../../lib/i18n.js';
  import { friendlyError, hasChartData } from '../../lib/app-detail.js';
  export let app;

  let period = '24h';
  const metrics = periodic((wanted) => api(`/api/metrics/apps/${encodeURIComponent(app.id)}?period=${wanted}`));
  onDestroy(metrics.stop);
  $: metrics.load(period);
  $: ({ data, loaded, error, errorDetail } = $metrics);
  $: fmtBytes = (v) => formatBytes(v, $locale);
  $: fmtPercent = (v) => percent(v, $locale);
  $: fmtRate = (v) => rate(v, $locale);
  $: statLabels = [$t('ap.charts.min'), $t('ap.charts.avg'), $t('ap.charts.peak')];
  $: s = data?.series ?? {};
  $: frame = data && { start: data.start, end: data.end, step: data.step };
  const color = 'var(--vl-blue)';
</script>

<div class="charts">
  <div><RangeToggle bind:value={period} /></div>
  {#if error}
    {@const failure = friendlyError(errorDetail || error, $t, 'ap.charts.failed')}
    <div class="honest" role="alert">
      <strong>{failure.message}</strong>
      <p>{failure.next}</p>
      {#if failure.detail}<small>{$t('ap.err.detail').replace('{detail}', failure.detail)}</small>{/if}
    </div>
  {/if}
  {#if data && !hasChartData(s)}
    <div class="honest" role="status">
      <strong>{$t('ap.charts.emptyTitle')}</strong>
      <p>{$t('ap.charts.emptyHint')}</p>
    </div>
  {:else if data}
    <div class="list" class:stale={loaded !== period}>
      <TimeChart title={$t('ap.charts.cpuTitle')} {...frame} format={fmtPercent} series={[{ name: $t('ap.charts.cpu'), color, ...s.cpu }]}>
        {#if s.cpu}<Stats items={stats(s.cpu, fmtPercent, statLabels)} />{/if}
      </TimeChart>
      <TimeChart title={$t('ap.usage.memory')} {...frame} base={1024} format={fmtBytes} series={[{ name: $t('ap.usage.memory'), color, ...s.memory }]}>
        {#if s.memory}<Stats items={stats(s.memory, fmtBytes, statLabels)} />{/if}
      </TimeChart>
      <TimeChart title={$t('ap.usage.network')} {...frame} base={1024} band={false} format={fmtRate}
        note={s.cpu && !s.rx ? $t('ap.charts.networkNote') : ''}
        series={[{ name: $t('ap.charts.received'), color, ...s.rx }, { name: $t('ap.charts.sent'), color: 'var(--vl-amber)', ...s.tx }]}>
        {#if s.rx}<Stats items={[[$t('ap.charts.received'), fmtBytes(s.rx.total)], [$t('ap.charts.sent'), fmtBytes(s.tx.total)]]} />{/if}
      </TimeChart>
    </div>
  {:else if !error}
    <Loading text={$t('ap.charts.reading')} />
  {/if}
</div>

<style>
  .charts, .list { display: flex; flex-direction: column; gap: 12px; min-width: 0; }
  .stale { opacity: 0.55; }
  .honest { display: flex; flex-direction: column; gap: 4px; padding: 12px; border: 1px dashed var(--vl-border-strong); border-radius: 10px; }
  .honest strong { font-size: 14px; }
  .honest p { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  .honest small { font-size: 12px; color: var(--vl-text-muted); }
</style>
