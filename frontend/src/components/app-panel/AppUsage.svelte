<script>
  // Uso atual do app: CPU, memória e rede, somando os containers. Atualiza enquanto a aba está aberta.
  import { onDestroy } from 'svelte';
  import { locale, t } from '../../lib/i18n.js';
  import { api } from '../../lib/api.js';
  import { formatBytes } from '../../lib/format.js';
  import { formatUptime } from '../../lib/host.js';
  export let app;

  let data = null;
  let error = '';
  let timer;
  let alive = true;
  onDestroy(() => { alive = false; clearTimeout(timer); });

  // Uma leitura por vez: cada uma leva de 1 a 2 s no Docker.
  async function read() {
    try { data = await api(`/api/apps/${encodeURIComponent(app.id)}/usage`); error = ''; }
    catch (e) { error = e.message; }
    if (alive) timer = setTimeout(read, 4000);
  }
  read();

  $: total = data?.total;
  $: main = data?.containers.find((c) => c.name === app.main.name);
  $: restarts = data?.containers.reduce((sum, c) => sum + c.restarts, 0) ?? 0;
</script>

<div class="tiles" aria-busy={!data && !error}>
  <div><span>CPU</span><strong>{total ? `${total.cpu_percent.toLocaleString($locale)}%` : '—'}</strong><small>{$t('hi.ofServer')}</small></div>
  <div><span>Memória</span><strong>{formatBytes(total?.memory_bytes)}</strong><small>em uso</small></div>
  <div><span>Rede</span><strong>↓ {formatBytes(total?.rx_bytes)}</strong><small>↑ {formatBytes(total?.tx_bytes)} desde o início</small></div>
  <div><span>No ar há</span><strong>{main?.started_at ? formatUptime((Date.now() - Date.parse(main.started_at)) / 1000) : '—'}</strong><small>{restarts ? `${restarts} reinício(s) automático(s)` : 'sem reinícios automáticos'}</small></div>
</div>
{#if error}<p>Não foi possível ler o uso agora: {error}</p>{/if}

<style>
  .tiles { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-bottom: 18px; }
  .tiles div { display: flex; flex-direction: column; gap: 3px; min-width: 0; padding: 12px; border: 1px solid var(--vl-border); border-radius: 10px; }
  span, small { font-size: 12px; color: var(--vl-text-muted); }
  strong { font-size: 18px; font-variant-numeric: tabular-nums; }
  p { margin: -8px 0 18px; font-size: 13px; color: var(--vl-text-muted); }
</style>
