<script>
  // Processador, memória, temperatura e rede do servidor no período escolhido.
  import { onDestroy } from 'svelte';
  import { t } from '../../lib/i18n.js';
  import { api } from '../../lib/api.js';
  import { celsius, percent, periodic, rate, stats } from '../../lib/metrics.js';
  import { formatBytes } from '../../lib/format.js';
  import Loading from '../Loading.svelte';
  import Stats from './Stats.svelte';
  import TimeChart from './TimeChart.svelte';

  export let period;

  const metrics = periodic((wanted) => api(`/api/metrics?period=${wanted}`));
  onDestroy(metrics.stop);
  $: metrics.load(period);
  $: ({ data, loaded, error } = $metrics);

  $: s = data?.series ?? {};
  $: frame = data && { start: data.start, end: data.end, step: data.step };
  const color = 'var(--vl-blue)';
</script>

{#if error}<p role="alert">{error}</p>{/if}
{#if data}
  <div class="grid" class:stale={loaded !== period}>
    <TimeChart title={$t('hi.cpu')} {...frame} top={100} format={percent} series={[{ name: $t('hi.cpu'), color, ...s.cpu }]}>
      {#if s.cpu}<Stats items={stats(s.cpu, percent)} />{/if}
    </TimeChart>
    <TimeChart title={$t('hi.memory')} {...frame} top={100} format={percent} series={[{ name: $t('hi.memory'), color, ...s.memory }]}>
      {#if s.memory}<Stats items={stats(s.memory, percent)} />{/if}
    </TimeChart>
    <TimeChart title={$t('hi.swap')} {...frame} top={100} format={percent} series={[{ name: $t('hi.swap'), color, ...s.swap }]}
      note={s.swap ? '' : $t('hi.noSwap')}>
      {#if s.swap}<Stats items={stats(s.swap, percent)} />{/if}
    </TimeChart>
    <TimeChart title={$t('hi.diskIo')} {...frame} base={1024} band={false} format={rate} series={[{ name: $t('hi.disk'), color, ...s.io }]}>
      {#if s.io}<Stats items={stats(s.io, rate)} />{/if}
    </TimeChart>
    <TimeChart title={$t('hi.cpuTemp')} {...frame} format={celsius} series={[{ name: $t('hi.temperature'), color, ...s.temp }]}
      note={s.temp ? '' : $t('hi.noTemp')}>
      {#if s.temp}<Stats items={stats(s.temp, celsius)} />{/if}
    </TimeChart>
    <TimeChart title={$t('hi.network')} {...frame} base={1024} band={false} format={rate}
      series={[{ name: $t('hi.received'), color, ...s.rx }, { name: $t('hi.sent'), color: 'var(--vl-amber)', ...s.tx }]}>
      {#if s.rx}<Stats items={[[$t('hi.received'), formatBytes(s.rx.total)], [$t('hi.sent'), formatBytes(s.tx.total)], [$t('hi.peakReceived'), rate(s.rx.max)], [$t('hi.peakSent'), rate(s.tx.max)]]} />{/if}
    </TimeChart>
  </div>
{:else if !error}
  <Loading text={$t('hi.readingMetrics')} />
{/if}

<style>
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 420px), 1fr)); gap: 14px; }
  .stale { opacity: 0.55; }
  p { margin: 0; font-size: 13px; color: var(--vl-red); }
</style>
