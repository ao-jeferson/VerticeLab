<script>
  // Cartão grande de uma métrica do host (CPU, memória, containers, uptime), aberto pela faixa de status.
  import Modal from './Modal.svelte';
  import { system, containers } from '../lib/live.js';
  import { formatUptime } from '../lib/host.js';
  export let kind;
  export let onClose;

  $: s = $system.data;
  $: list = $containers.data ? $containers.data.containers || [] : null;
  $: memPercent = s && s.mem_total_gb ? Math.round((100 * s.mem_used_gb) / s.mem_total_gb) : null;

  const titles = { cpu: 'Processador', memory: 'Memória', containers: 'Containers', uptime: 'Tempo ligado' };
  $: title = titles[kind] ?? 'Host';
</script>

<Modal {title} {onClose} wide>
  {#if kind === 'cpu'}
    <p class="big">{s ? `${s.cpu_percent_est ?? 0}%` : '—'}</p>
    <p class="muted">{s?.cpu_model ?? 'Sem dados do host'} · {s?.cpu_cores ?? '—'} núcleos</p>
    {#if s?.load_1min != null}<p class="muted">Carga de 1 min: {s.load_1min}</p>{/if}
  {:else if kind === 'memory'}
    <p class="big">{s ? `${s.mem_used_gb} GB` : '—'}</p>
    <p class="muted">{s ? `de ${s.mem_total_gb} GB · ${memPercent}% em uso` : 'Sem dados do host'}</p>
  {:else if kind === 'containers'}
    <p class="big">{list ? `${list.filter((c) => c.status === 'running').length}/${list.length}` : '—'}</p>
    <p class="muted">containers em execução</p>
  {:else if kind === 'uptime'}
    <p class="big">{formatUptime(s?.uptime_seconds)}</p>
    <p class="muted">{s ? `Host ${s.hostname}` : 'Sem dados do host'}</p>
  {/if}
  <p class="muted note">Para histórico, gráficos e lista completa, abra Operação.</p>
</Modal>

<style>
  .big { margin: 4px 0; font-size: 36px; font-weight: 700; font-variant-numeric: tabular-nums; }
  .muted { margin: 4px 0; color: var(--vl-text-muted); font-size: 14px; }
  .note { margin-top: 14px; font-size: 13px; }
</style>
