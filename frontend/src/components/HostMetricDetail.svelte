<script>
  // Cartão grande de uma métrica do host (CPU, memória, containers, uptime), aberto pela faixa de status.
  import Modal from './Modal.svelte';
  import { system, containers } from '../lib/live.js';
  import { formatUptime } from '../lib/host.js';
  import { t, locale } from '../lib/i18n.js';
  export let kind;
  export let onClose;

  $: s = $system.data;
  $: list = $containers.data ? $containers.data.containers || [] : null;
  $: memPercent = s && s.mem_total_gb ? Math.round((100 * s.mem_used_gb) / s.mem_total_gb) : null;

  $: titles = { cpu: $t('op.metric.cpu'), memory: $t('op.metric.memory'), containers: $t('op.metric.containers'), uptime: $t('op.metric.uptime') };
  $: num = (v, digits = 1) => Number(v).toLocaleString($locale, { minimumFractionDigits: digits, maximumFractionDigits: digits });
  $: title = titles[kind] ?? 'Host';
</script>

<Modal {title} {onClose} wide>
  {#if kind === 'cpu'}
    <p class="big">{s ? `${s.cpu_percent_est ?? 0}%` : '—'}</p>
    <p class="muted">{s?.cpu_model ?? $t('host.noData')} · {s?.cpu_cores != null ? $t('ov.cores').replace('{count}', s.cpu_cores) : '—'}</p>
    {#if s?.load_1min != null}<p class="muted">{$t('op.load1minDetail').replace('{value}', num(s.load_1min, 2))}</p>{/if}
  {:else if kind === 'memory'}
    <p class="big">{s ? `${num(s.mem_used_gb)} GB` : '—'}</p>
    <p class="muted">{s ? $t('op.memInUse').replace('{total}', num(s.mem_total_gb)).replace('{percent}', memPercent) : $t('host.noData')}</p>
  {:else if kind === 'containers'}
    <p class="big">{list ? `${list.filter((c) => c.status === 'running').length}/${list.length}` : '—'}</p>
    <p class="muted">{$t('op.containersRunningLabel')}</p>
  {:else if kind === 'uptime'}
    <p class="big">{formatUptime(s?.uptime_seconds)}</p>
    <p class="muted">{s ? $t('op.hostName').replace('{name}', s.hostname) : $t('host.noData')}</p>
  {/if}
  <p class="muted note">{$t('op.metricNote')}</p>
</Modal>

<style>
  .big { margin: 4px 0; font-size: 36px; font-weight: 700; font-variant-numeric: tabular-nums; }
  .muted { margin: 4px 0; color: var(--vl-text-muted); font-size: 14px; }
  .note { margin-top: 14px; font-size: 13px; }
</style>
