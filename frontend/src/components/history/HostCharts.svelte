<script>
  // Processador, memória, temperatura e rede do servidor no período escolhido.
  import { onDestroy } from 'svelte';
  import { api } from '../../lib/api.js';
  import { formatBytes } from '../../lib/format.js';
  import Loading from '../Loading.svelte';
  import Stats from './Stats.svelte';
  import TimeChart from './TimeChart.svelte';

  export let period;

  let data = null;
  let loaded = '';
  let error = '';
  let timer;
  let alive = true;
  onDestroy(() => { alive = false; clearTimeout(timer); });

  async function load(wanted) {
    clearTimeout(timer);
    try {
      const next = await api(`/api/metrics?period=${wanted}`);
      if (!alive || wanted !== period) return;
      data = next; loaded = wanted; error = '';
    } catch (e) {
      if (wanted === period) error = `Não foi possível ler as métricas: ${e.message}`;
    }
    if (alive && wanted === period) timer = setTimeout(() => load(wanted), 60000);
  }
  $: load(period);

  const number = (v, digits = 1) => v.toLocaleString('pt-BR', { maximumFractionDigits: digits });
  const percent = (v) => `${number(v)}%`;
  const celsius = (v) => `${number(v)} °C`;
  const rate = (v) => `${formatBytes(v)}/s`;
  const stats = (s, format) => [['Mínimo', format(s.min)], ['Média', format(s.avg)], ['Pico', format(s.max)]];

  $: s = data?.series ?? {};
  $: frame = data && { start: data.start, end: data.end, step: data.step };
  const color = 'var(--vl-blue)';
</script>

{#if error}<p role="alert">{error}</p>{/if}
{#if data}
  <div class="grid" class:stale={loaded !== period}>
    <TimeChart title="Processador" {...frame} top={100} format={percent} series={[{ name: 'Processador', color, ...s.cpu }]}>
      {#if s.cpu}<Stats items={stats(s.cpu, percent)} />{/if}
    </TimeChart>
    <TimeChart title="Memória" {...frame} top={100} format={percent} series={[{ name: 'Memória', color, ...s.memory }]}>
      {#if s.memory}<Stats items={stats(s.memory, percent)} />{/if}
    </TimeChart>
    <TimeChart title="Temperatura do processador" {...frame} format={celsius} series={[{ name: 'Temperatura', color, ...s.temp }]}
      note={s.temp ? '' : 'Este servidor não informa a temperatura do processador. É o normal em máquinas virtuais.'}>
      {#if s.temp}<Stats items={stats(s.temp, celsius)} />{/if}
    </TimeChart>
    <TimeChart title="Rede" {...frame} base={1024} band={false} format={rate}
      series={[{ name: 'Recebido', color, ...s.rx }, { name: 'Enviado', color: 'var(--vl-amber)', ...s.tx }]}>
      {#if s.rx}<Stats items={[['Recebido', formatBytes(s.rx.total)], ['Enviado', formatBytes(s.tx.total)], ['Pico recebido', rate(s.rx.max)], ['Pico enviado', rate(s.tx.max)]]} />{/if}
    </TimeChart>
  </div>
{:else if !error}
  <Loading text="Lendo as métricas…" />
{/if}

<style>
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 420px), 1fr)); gap: 14px; }
  .stale { opacity: 0.55; }
  p { margin: 0; font-size: 13px; color: var(--vl-red); }
</style>
