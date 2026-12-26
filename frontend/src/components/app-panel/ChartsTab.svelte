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
  export let app;

  let period = '24h';
  const metrics = periodic((wanted) => api(`/api/metrics/apps/${encodeURIComponent(app.id)}?period=${wanted}`));
  onDestroy(metrics.stop);
  $: metrics.load(period);
  $: ({ data, loaded, error } = $metrics);
  $: s = data?.series ?? {};
  $: frame = data && { start: data.start, end: data.end, step: data.step };
  const color = 'var(--vl-blue)';
</script>

<div class="charts">
  <div><RangeToggle bind:value={period} /></div>
  {#if error}<p role="alert">{error}</p>{/if}
  {#if data}
    <div class="list" class:stale={loaded !== period}>
      <TimeChart title="Processador, em % do servidor" {...frame} format={percent} series={[{ name: 'Processador', color, ...s.cpu }]}>
        {#if s.cpu}<Stats items={stats(s.cpu, percent)} />{/if}
      </TimeChart>
      <TimeChart title="Memória" {...frame} base={1024} format={formatBytes} series={[{ name: 'Memória', color, ...s.memory }]}>
        {#if s.memory}<Stats items={stats(s.memory, formatBytes)} />{/if}
      </TimeChart>
      <TimeChart title="Rede" {...frame} base={1024} band={false} format={rate}
        note={s.cpu && !s.rx ? 'Este app usa a rede do servidor ou a de outro container, e o Docker não separa o tráfego dele.' : ''}
        series={[{ name: 'Recebido', color, ...s.rx }, { name: 'Enviado', color: 'var(--vl-amber)', ...s.tx }]}>
        {#if s.rx}<Stats items={[['Recebido', formatBytes(s.rx.total)], ['Enviado', formatBytes(s.tx.total)]]} />{/if}
      </TimeChart>
    </div>
  {:else if !error}
    <Loading text="Lendo as métricas…" />
  {/if}
</div>

<style>
  .charts, .list { display: flex; flex-direction: column; gap: 12px; min-width: 0; }
  .stale { opacity: 0.55; }
  p { margin: 0; font-size: 13px; color: var(--vl-red); }
</style>
