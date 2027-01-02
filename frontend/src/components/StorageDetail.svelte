<script>
  import Modal from './Modal.svelte';
  import { onDestroy } from 'svelte';
  import Loading from './Loading.svelte';
  import Progress from './Progress.svelte';
  import { system, smart, me } from '../lib/live.js';
  import { apiPost } from '../lib/api.js';
  import { formatWhen } from '../lib/versions.js';
  import { smartStatus } from '../lib/host.js';
  import { t, locale } from '../lib/i18n.js';
  export let onClose;

  $: disks = $system.data?.disks ?? [];
  $: loading = $system.data?.disks_loading;
  $: error = $system.data?.disks_error;
  $: isAdmin = $me.data?.role === 'admin';
  // Falha na consulta conta como erro de cada disco, para não ficar em "Lendo" para sempre.
  $: smartFailed = $smart.error || $smart.data?.message;
  $: smartOf = (name) => $smart.data?.disks?.find((x) => x.name === name) ?? (smartFailed ? { state: 'error' } : null);

  // Enquanto algum teste roda, a leitura do SMART volta a cada 3 s, para a barra andar (o painel lê a cada 15 s).
  $: anyTestRunning = ($smart.data?.disks ?? []).some((x) => x.test?.running);
  let fastTimer = null;
  $: if (anyTestRunning && !fastTimer) fastTimer = setInterval(() => smart.refresh(), 3000);
  $: if (!anyTestRunning && fastTimer) { clearInterval(fastTimer); fastTimer = null; }
  onDestroy(() => { if (fastTimer) clearInterval(fastTimer); });

  // Início do teste por disco: { busy } ou { text, failed }.
  let asked = {};
  async function startTest(name, kind) {
    asked = { ...asked, [name]: { busy: true } };
    try {
      await apiPost(`/api/disks/${encodeURIComponent(name)}/smart-test`, { kind });
      asked = { ...asked, [name]: { text: $t('op.testStarted').replace('{label}', kind === 'long' ? $t('op.testLong') : $t('op.testShort')) } };
      smart.refresh();
    } catch (e) {
      asked = { ...asked, [name]: { text: e.message, failed: true } };
    }
  }

  $: num = (v, digits = 0) => Number(v).toLocaleString($locale, { minimumFractionDigits: digits, maximumFractionDigits: digits });
  $: smartLabels = {
    reading: $t('op.smartReading'), standby: $t('op.smartStandby'), unsupported: $t('op.smartUnsupported'),
    readFailed: $t('op.smartReadFailed'), failurePredicted: $t('op.smartFailurePredicted'),
    noVerdict: $t('op.smartNoVerdict'), attention: $t('op.smartAttention'), healthy: $t('op.smartHealthy'),
  };
  $: facts = (d, x) => [
    [$t('op.fact.type'), d.type],
    [$t('op.fact.capacity'), d.size_gb != null ? `${num(d.size_gb, 1)} GB` : null],
    [$t('op.fact.temperature'), x?.temp_c != null ? `${num(x.temp_c)} °C` : null],
    [$t('op.fact.uptime'), x?.power_on_hours != null ? `${num(x.power_on_hours)} h` : null],
    [$t('op.fact.powerCycles'), x?.power_cycles != null ? num(x.power_cycles) : null],
    [$t('op.fact.wear'), x?.wear_percent != null ? `${num(x.wear_percent)}%` : null],
    [$t('op.fact.reallocated'), x?.reallocated != null ? num(x.reallocated) : null],
    [$t('op.fact.pending'), x?.pending != null ? num(x.pending) : null],
    [$t('op.fact.uncorrectable'), x?.uncorrectable != null ? num(x.uncorrectable) : null],
    [$t('op.fact.mediaErrors'), x?.media_errors != null ? num(x.media_errors) : null],
    [$t('op.fact.serial'), x?.serial],
    [$t('op.fact.firmware'), x?.firmware],
  ].filter(([, v]) => v != null && v !== '');
</script>

<Modal title={$t('op.storage')} {onClose}>
  {#if error}<p class="note">{error} {$t('op.staleUsage')}</p>{/if}
  {#each disks as d (d.device)}
    {@const pool = d.type === 'Pool ZFS'}
    {@const x = pool ? null : smartOf(d.device)}
    {@const [color, label] = smartStatus(x, smartLabels)}
    <section>
      <div class="head">
        <div>
          <h3>{d.model || x?.model || d.type}</h3>
          <small>{d.device}</small>
        </div>
        {#if !pool}<span class="vl-badge {color ? `vl-badge-${color}` : ''}">{label}</span>{/if}
      </div>

      {#each d.volumes.length ? d.volumes : d.percent != null ? [d] : [] as v}
        <div class="vol">
          <div class="line"><span>{v.mount}{v.fs ? ` · ${v.fs}` : ''}</span><strong>{v.percent != null ? `${v.percent}%` : '—'}</strong></div>
          <div class="bar"><div class:full={!v.read_only && v.percent > 85} style="width: {v.percent ?? 0}%"></div></div>
          <small>
            {v.percent != null ? $t('op.usedOf').replace('{used}', num(v.used_gb, 1)).replace('{total}', num(v.total_gb, 1)) : loading ? $t('op.readingUsage') : $t('op.usageUnavailable')}{v.read_only ? ` · ${$t('op.readOnly')}` : ''}{v.disks?.length > 1 ? ` · ${$t('op.splitAcross').replace('{disks}', v.disks.join(', '))}` : ''}
          </small>
        </div>
      {:else}
        <p class="note">{$t('op.noVolume')}</p>
      {/each}

      <dl>
        {#each facts(d, x) as [k, v]}<div><dt>{k}</dt><dd>{v}</dd></div>{/each}
      </dl>

      {#if x?.state === 'unsupported'}
        <p class="note">{$t('op.noSmart')}</p>
      {:else if x?.state === 'standby'}
        <p class="note">{$t('op.diskStandby')}</p>
      {/if}

      {#if x?.changes?.length}
        <ul class="changes" aria-label={$t('op.smartChangesAria')}>
          {#each x.changes as c}<li class:worse={c.worse}>{formatWhen(c.time, undefined, false, $locale)}: {c.text}</li>{/each}
        </ul>
      {/if}

      {#if x?.test?.running}
        <p class="note">{$t('op.smartRunning')}</p>
        <Progress value={x.test.progress} label={$t('op.smartTestOn').replace('{device}', d.device)} />
      {:else if x?.test?.available}
        <p class="note">
          {#if x.test.last}{$t('op.lastTest').replace('{hours}', num(x.test.last.hours)).replace('{result}', x.test.last.passed ? $t('op.lastTestPassed') : x.test.last.detail || $t('op.lastTestNotDone'))}{:else}{$t('op.noSmartTest')}{/if}
        </p>
        {#if isAdmin}
          <div class="actions">
            {#each [['short', $t('op.testShort')], ['long', $t('op.testLong')]] as [kind, text]}
              <button type="button" class="vl-btn" disabled={asked[d.device]?.busy} on:click={() => startTest(d.device, kind)}>{text}</button>
            {/each}
          </div>
        {/if}
      {/if}
      {#if asked[d.device]?.text}<p class="note" class:failed={asked[d.device].failed} role="status">{asked[d.device].text}</p>{/if}
    </section>
  {:else}
    {#if $system.loading}<Loading text={$t('op.readingDisks')} />{:else}<p class="note">{$system.error ? $t('op.disksReadError').replace('{error}', $system.error) : $t('op.noDisks')}</p>{/if}
  {/each}
</Modal>

<style>
  section { padding: 14px; border: 1px solid var(--vl-border); border-radius: 10px; }
  section + section { margin-top: 12px; }
  .head, .line { display: flex; align-items: flex-start; justify-content: space-between; gap: 10px; }
  .head .vl-badge { flex: none; }
  h3 { margin: 0; font-size: 14px; font-weight: 600; overflow-wrap: anywhere; }
  small { font-size: 12px; color: var(--vl-text-muted); }
  .vol { margin-top: 12px; font-size: 13px; }
  .line span { overflow-wrap: anywhere; }
  .bar { height: 6px; margin: 5px 0 4px; border-radius: 99px; background: var(--vl-border); overflow: hidden; }
  .bar div { height: 100%; background: var(--vl-accent); }
  .bar div.full { background: var(--vl-red); }
  dl { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(150px, 45%), 1fr)); gap: 10px; margin: 14px 0 0; }
  dt { font-size: 12px; color: var(--vl-text-muted); }
  dd { margin: 2px 0 0; font-size: 13px; font-weight: 500; overflow-wrap: anywhere; }
  .note { margin: 12px 0 0; font-size: 13px; color: var(--vl-text-muted); }
  .changes { margin: 12px 0 0; padding-left: 18px; font-size: 13px; color: var(--vl-text-muted); }
  .changes .worse { color: var(--vl-red); }
  .note.failed { color: var(--vl-red); }
  .actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }
</style>
