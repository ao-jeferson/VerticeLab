<script>
  // Uso atual do app: CPU, memória e rede, somando os containers. Atualiza enquanto a aba está aberta.
  // Estado honesto (redesenho 02/01/2027): parado, carregando, erro e sem leitura
  // são caixas explicadas — tile com "—" morto não aparece.
  import { onDestroy } from 'svelte';
  import { locale, t } from '../../lib/i18n.js';
  import { api } from '../../lib/api.js';
  import { formatBytes } from '../../lib/format.js';
  import { formatUptime } from '../../lib/host.js';
  import { friendlyError, usageState } from '../../lib/app-detail.js';
  import Loading from '../Loading.svelte';
  export let app;

  let data = null;
  let error = null;
  let timer;
  let alive = true;
  let reading = false;
  let scheduled = false;
  onDestroy(() => { alive = false; clearTimeout(timer); });

  $: state = usageState({ appState: app.state, data, error });
  $: total = data?.total;
  $: main = data?.containers.find((c) => c.name === app.main.name);
  $: restarts = data?.containers.reduce((sum, c) => sum + c.restarts, 0) ?? 0;
  $: failure = error ? friendlyError(error, $t, 'ap.usage.failed') : null;

  // Uma leitura por vez: cada uma leva de 1 a 2 s no Docker. Parado não lê:
  // se o app iniciar com a aba aberta, a leitura começa sozinha.
  async function read() {
    if (!alive || reading || app.state === 'stopped') return;
    reading = true;
    try { data = await api(`/api/apps/${encodeURIComponent(app.id)}/usage`); error = null; }
    catch (e) { error = e; }
    reading = false;
    if (alive && app.state !== 'stopped') {
      scheduled = true;
      timer = setTimeout(() => { scheduled = false; read(); }, 4000);
    }
  }
  $: if (app.state !== 'stopped' && !reading && !scheduled) read();
  $: if (app.state === 'stopped') { clearTimeout(timer); scheduled = false; }
</script>

{#if state === 'stopped'}
  <div class="honest" role="status">
    <strong>{$t('ap.usage.stoppedTitle')}</strong>
    <p>{$t('ap.usage.stoppedHint')}</p>
  </div>
{:else if state === 'loading'}
  <div class="honest" aria-busy="true"><Loading text={$t('ap.usage.loading')} /></div>
{:else if state === 'error'}
  <div class="honest" role="alert">
    <strong>{failure.message}</strong>
    <p>{failure.next}</p>
    {#if failure.detail}<small>{$t('ap.err.detail').replace('{detail}', failure.detail)}</small>{/if}
  </div>
{:else if state === 'empty'}
  <div class="honest" role="status">
    <strong>{$t('ap.usage.emptyTitle')}</strong>
    <p>{$t('ap.usage.emptyHint')}</p>
  </div>
{:else}
  <div class="tiles">
    {#if total?.cpu_percent != null}
      <div><span>CPU</span><strong>{total.cpu_percent.toLocaleString($locale)}%</strong><small>{$t('ap.usage.ofServer')}</small></div>
    {/if}
    {#if total?.memory_bytes != null}
      <div><span>{$t('ap.usage.memory')}</span><strong>{formatBytes(total.memory_bytes, $locale)}</strong><small>{$t('ap.usage.inUse')}</small></div>
    {/if}
    {#if total?.rx_bytes != null}
      <div><span>{$t('ap.usage.network')}</span><strong>↓ {formatBytes(total.rx_bytes, $locale)}</strong><small>{$t('ap.usage.sinceStart').replace('{size}', formatBytes(total.tx_bytes ?? 0, $locale))}</small></div>
    {/if}
    {#if main?.started_at}
      <div><span>{$t('ap.usage.upFor')}</span><strong>{formatUptime((Date.now() - Date.parse(main.started_at)) / 1000)}</strong><small>{restarts ? $t('ap.usage.restarts').replace('{count}', restarts) : $t('ap.usage.noRestarts')}</small></div>
    {/if}
  </div>
  {#if error}<p class="stale" role="status">{$t('ap.usage.stale')}{#if failure?.detail} <small>{$t('ap.err.detail').replace('{detail}', failure.detail)}</small>{/if}</p>{/if}
{/if}

<style>
  .tiles { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-bottom: 18px; }
  .tiles div { display: flex; flex-direction: column; gap: 3px; min-width: 0; padding: 12px; border: 1px solid var(--vl-border); border-radius: 10px; }
  span, small { font-size: 12px; color: var(--vl-text-muted); }
  strong { font-size: 18px; font-variant-numeric: tabular-nums; }
  .honest {
    display: flex; flex-direction: column; gap: 4px; margin-bottom: 18px;
    padding: 12px; border: 1px dashed var(--vl-border-strong); border-radius: 10px;
  }
  .honest strong { font-size: 14px; }
  .honest p { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  .stale { margin: -8px 0 18px; font-size: 13px; color: var(--vl-text-muted); }
</style>
