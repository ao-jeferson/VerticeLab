<script>
  import { onMount, onDestroy } from 'svelte';
  import { locale, t } from '../../../lib/i18n.js';
  import { ChartPie } from 'lucide-svelte';
  import { api, apiPost } from '../../../lib/api.js';
  import { installedApps, system } from '../../../lib/live.js';
  import Loading from '../../../components/Loading.svelte';
  import Collapsible from '../../../components/Collapsible.svelte';
  import { countBadge } from '../../../lib/collapse.js';

  let scan = null, error = '', timer, following = true, controller = null;

  const size = (bytes) => bytes == null ? $t('cfg.disk.cantSum')
    : bytes >= 1e12 ? `${(bytes / 1e12).toLocaleString($locale, { maximumFractionDigits: 2 })} TB`
    : bytes >= 1e9 ? `${(bytes / 1e9).toLocaleString($locale, { maximumFractionDigits: 1 })} GB`
    : `${Math.round(bytes / 1e6)} MB`;
  $: humanNames = new Map(($installedApps.data ?? []).flatMap((a) => [[a.key, a.name], [a.id, a.name]]).filter(([k, v]) => k && v));
  const label = (name) => name === 'verticelab' ? 'VerticeLab' : humanNames.get(name) ?? name;

  function follow() {
    clearTimeout(timer);
    if (following && scan?.running) timer = setTimeout(load, 3000);
  }

  async function load() {
    controller?.abort();
    controller = new AbortController();
    try { scan = await api('/api/host/disk-usage', { signal: controller.signal, timeoutMs: 20000 }); error = ''; }
    catch (e) { if (e?.name !== 'AbortError') error = $t('cfg.disk.readError'); }
    follow();
  }

  async function start() {
    following = true;
    try { scan = await apiPost('/api/host/disk-usage', {}, 'POST', { timeoutMs: 20000 }); error = ''; }
    catch (e) { error = e.message; }
    follow();
  }

  // A varredura roda no servidor; parar de acompanhar só solta esta tela.
  function stopFollowing() {
    following = false;
    clearTimeout(timer);
    controller?.abort();
  }

  // Arquivos maiores de cada pasta, por caminho: { loading } | { files } | { error }.
  let top = {};

  async function toggleTop(path) {
    if (top[path]) { const { [path]: _, ...rest } = top; top = rest; return; }
    top = { ...top, [path]: { loading: true } };
    try {
      const r = await api(`/api/host/disk-usage/files?path=${encodeURIComponent(path)}`, { timeoutMs: 30000 });
      top = { ...top, [path]: { files: r.files } };
    } catch (e) {
      top = { ...top, [path]: { error: e.message } };
    }
  }

  onMount(load);
  onDestroy(() => { clearTimeout(timer); controller?.abort(); });

  // Um volume que abrange mais de um disco aparece em cada um deles: mostra uma vez só, pelo caminho.
  $: partitions = [...new Map(($system.data?.disks ?? [])
    .flatMap((d) => d.volumes?.length ? d.volumes : [d])
    .filter((v) => v.percent != null)
    .map((v) => [v.mount, v])).values()];
  $: largest = Math.max(1, ...(scan?.apps ?? []).map((a) => a.size));
</script>

<div class="panel vl-glass">
  <div class="panel-head"><h3><ChartPie size={16} /> {$t('cfg.disk.title')}</h3></div>

  <Collapsible id="disco-particoes" title={$t('cfg.disk.partitions')} badge={countBadge(partitions.length)} forceOpen={partitions.some((p) => p.percent > 85)}>
  {#each partitions as p (p.mount)}
    <div class="item">
      <span class="line"><span class="name">{p.mount}</span><span class="muted">{p.used_gb.toLocaleString($locale)} {$t('cfg.disk.of')} {p.total_gb.toLocaleString($locale)} GB · {p.percent.toLocaleString($locale)}%</span></span>
      <span class="bar"><span class="fill" class:warn={p.percent > 85} style="width: {p.percent}%"></span></span>
    </div>
  {:else}
    <p class="muted">{#if $system.loading || $system.data?.disks_loading}<Loading inline text={$t('cfg.disk.readingPartitions')} />{:else}{$t('cfg.disk.noPartitions')}{/if}</p>
  {/each}
  </Collapsible>

  <Collapsible id="disco-apps" title={$t('cfg.disk.appData')} badge={countBadge(scan?.apps?.length ?? 0)}>
  {#each scan?.apps ?? [] as a (a.apps.join())}
    <details class="item">
      <summary>
        <span class="line"><span class="name">{a.apps.map(label).join(', ')}{a.apps.length > 1 ? $t('cfg.disk.shared') : ''}</span><span class="muted">{size(a.size)}</span></span>
        <span class="bar"><span class="fill" style="width: {(100 * a.size) / largest}%"></span></span>
      </summary>
      <ul>{#each a.folders as f (f.path)}
        <li class="folder">
          <span class="line"><span class="name">{f.path}</span><span class="muted">{size(f.size)}</span></span>
          <span class="row"><button class="vl-btn" disabled={top[f.path]?.loading} on:click|preventDefault={() => toggleTop(f.path)}>{$t(top[f.path] ? 'cfg.disk.hideFiles' : 'cfg.disk.largestFiles')}</button>
            {#if top[f.path]?.loading}<Loading inline text={$t('cfg.disk.listing')} />{/if}</span>
          {#if top[f.path]?.error}<p class="msg-error" role="alert">{top[f.path].error}</p>{/if}
          {#if top[f.path]?.files}
            <ul class="top">{#each top[f.path].files as file (file.path)}<li><span class="name">{file.path}</span><span class="muted">{size(file.size)}</span></li>{:else}<li class="muted">{$t('cfg.disk.noFiles')}</li>{/each}</ul>
          {/if}
        </li>
      {/each}</ul>
    </details>
  {:else}
    {#if scan?.finished_at && !scan.running}<p class="muted">{$t('cfg.disk.noAppData')}</p>{/if}
  {/each}
  </Collapsible>
  <p class="muted">{$t('cfg.disk.help')}</p>
  {#if error || scan?.error}<p class="msg-error" role="alert">{error || scan.error}</p>{/if}
  <div class="row">
    <button class="vl-btn" disabled={!scan || scan.running} on:click={start}>{$t(scan?.finished_at ? 'cfg.disk.sumAgain' : 'cfg.disk.sumByApp')}</button>
    {#if scan?.running && following}<Loading inline text={$t('cfg.disk.summing').replace('{done}', Math.min(scan.done + 1, scan.total)).replace('{total}', scan.total)} />
      <button class="vl-btn vl-btn-sm" type="button" on:click={stopFollowing}>{$t('cfg.disk.stopFollowing')}</button>
    {:else if scan?.running}<span class="muted">{$t('cfg.disk.stillRunning')}</span>
      <button class="vl-btn vl-btn-sm" type="button" on:click={() => { following = true; load(); }}>{$t('cfg.disk.followAgain')}</button>
    {:else if scan?.finished_at}<span class="muted">{$t('cfg.disk.sumFrom').replace('{when}', new Date(scan.finished_at * 1000).toLocaleString($locale, { dateStyle: 'short', timeStyle: 'short' }))}</span>{/if}
  </div>
</div>

<style>
  .panel { padding: 18px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; gap: 12px; }
  .panel-head h3 { margin: 0; display: flex; align-items: center; gap: 8px; font-size: 15px; }
  h4 { margin: 4px 0 0; font-size: 13px; }
  p { margin: 0; font-size: 13px; }
  .muted { font-size: 13px; color: var(--vl-text-muted); }
  .msg-error { color: var(--vl-red); }
  .item { display: flex; flex-direction: column; gap: 5px; font-size: 13px; }
  details.item { display: block; }
  summary { cursor: pointer; display: flex; flex-direction: column; gap: 5px; list-style: none; }
  summary::-webkit-details-marker { display: none; }
  .line, li { display: flex; justify-content: space-between; gap: 12px; }
  .name { min-width: 0; overflow-wrap: anywhere; }
  .line .muted, li .muted { white-space: nowrap; }
  .bar { display: block; height: 6px; border-radius: 999px; background: var(--vl-border); overflow: hidden; }
  .fill { display: block; height: 100%; border-radius: inherit; background: var(--vl-accent); }
  .fill.warn { background: var(--vl-amber); }
  ul { list-style: none; margin: 8px 0 0; padding: 0 0 0 12px; display: flex; flex-direction: column; gap: 6px; }
  .row { display: flex; gap: 10px; flex-wrap: wrap; align-items: center; }
  .folder { display: flex; flex-direction: column; gap: 6px; }
  .folder > .line { display: flex; justify-content: space-between; gap: 12px; }
  ul.top { margin: 0 0 0 12px; padding: 0; gap: 4px; }
  ul.top li { font-size: 12px; }
</style>
