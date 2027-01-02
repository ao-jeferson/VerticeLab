<script>
  // Diagnóstico do container: achados com severidade e fonte, ações em ordem de risco
  // (ver primeiro; destrutivo confirma) e re-diagnóstico depois da ação: resolveu, continua ou piorou.
  import { onMount } from 'svelte';
  import { api } from '../../lib/api.js';
  import { appAction } from '../../lib/app-actions.js';
  import { DIAGNOSIS_STATES, compareDiagnoses, diagnosisSummary, formatBytes } from '../../lib/diagnosis.js';
  import { friendlyError } from '../../lib/app-detail.js';
  import { t } from '../../lib/i18n.js';
  import Loading from '../Loading.svelte';
  import Collapsible from '../Collapsible.svelte';
  export let app;
  export let isAdmin = false;
  export let onTab = () => {};

  let data = null, error = null, loading = false, busy = '', outcome = '', actionError = null;
  $: tone = data ? DIAGNOSIS_STATES[data.state] ?? DIAGNOSIS_STATES.attention : null;
  $: summary = data ? diagnosisSummary(data, $t) : '';
  $: facts = data?.facts ?? {};
  $: resources = facts.resources;

  async function fetchDiagnosis() {
    return api(`/api/apps/${encodeURIComponent(app.id)}/diagnosis`);
  }
  async function load() {
    loading = true;
    try { data = await fetchDiagnosis(); error = null; }
    catch (e) { error = e; }
    loading = false;
  }
  onMount(load);

  async function run(cause, action) {
    if (action.kind === 'navigate') { onTab(action.target); return; }
    if (action.confirm && !confirm(`${action.label} — ${app.id}. ${$t('diag.confirmAction')}`)) return;
    busy = `${cause.id}:${action.action}`; outcome = ''; actionError = null;
    const before = data;
    try {
      await appAction(app.id, action.action);
      data = await fetchDiagnosis();
      const verdict = compareDiagnoses(before, data, cause.id);
      outcome = $t(verdict === 'resolved' ? 'diag.resolved' : verdict === 'worse' ? 'diag.worse' : 'diag.stillThere');
    } catch (e) { actionError = e; }
    busy = '';
  }
</script>

{#if error}
  {@const failure = friendlyError(error, $t, 'diag.failed')}
  <div class="honest" role="alert">
    <strong>{failure.message}</strong>
    <p>{failure.next}</p>
    {#if failure.detail}<small>{$t('ap.err.detail').replace('{detail}', failure.detail)}</small>{/if}
    <button class="vl-btn vl-btn-sm" type="button" disabled={loading} on:click={load}>{loading ? $t('diag.checking') : $t('diag.retry')}</button>
  </div>
{:else if !data}
  <Loading text={$t('diag.checking')} />
{:else}
  <div class="status">
    <span class="vl-badge vl-badge-{tone.tone}">{$t(tone.labelKey)}</span>
    <p class="muted">{summary}</p>
    <button class="vl-btn vl-btn-sm" type="button" disabled={loading} on:click={load}>{loading ? $t('diag.checking') : $t('diag.recheck')}</button>
  </div>
  {#if outcome}<p class="outcome" role="status"><strong>{$t('diag.beforeAfter')}:</strong> {outcome}</p>{/if}
  {#if actionError}
    {@const failure = friendlyError(actionError, $t, 'diag.actionFailed')}
    <div class="honest" role="alert">
      <strong>{failure.message}</strong>
      <p>{failure.next}</p>
      {#if failure.detail}<small>{$t('ap.err.detail').replace('{detail}', failure.detail)}</small>{/if}
    </div>
  {/if}

  <section class="facts" aria-label={$t('diag.facts')}>
    <Collapsible id="diag-facts" title={$t('diag.facts')} defaultOpen={false}>
    <dl>
      <div><dt>{$t('diag.image')}</dt><dd>{facts.image ?? $t('diag.noReading')}{facts.image_version ? ` · ${$t('diag.version')} ${facts.image_version}` : ''}</dd></div>
      <div><dt>{$t('diag.networks')}</dt><dd>{facts.networks?.length ? facts.networks.map((n) => n.ip ? `${n.name} (${n.ip})` : n.name).join(', ') : $t('diag.noReading')}</dd></div>
      <div><dt>{$t('diag.volumes')}</dt><dd>{facts.mounts?.length ? facts.mounts.map((m) => `${m.destination}${m.rw ? '' : ' (ro)'}`).join(', ') : $t('diag.noReading')}</dd></div>
      <div><dt>{$t('diag.dependencies')}</dt><dd>{facts.dependencies?.length ? facts.dependencies.map((d) => `${d.service}: ${d.status}`).join(', ') : $t('diag.noReading')}</dd></div>
      <div><dt>{$t('diag.cpu')}</dt><dd>{resources ? `${resources.cpu_percent}%` : $t('diag.noReading')}</dd></div>
      <div><dt>{$t('diag.memory')}</dt><dd>{resources ? `${formatBytes(resources.memory_bytes)}${resources.memory_limit_bytes ? ` / ${formatBytes(resources.memory_limit_bytes)} (${resources.memory_percent}%)` : ''}` : $t('diag.noReading')}</dd></div>
    </dl>
    </Collapsible>
  </section>

  {#each data.causes as cause (cause.id)}
    <section class="cause" class:info={cause.level === 'info'}>
      <div class="cause-head">
        <h3>{cause.title}</h3>
        <span class="sev sev-{cause.severity}">{$t(`diag.severity.${cause.severity}`)}</span>
        <span class="source">{$t('diag.source')}: {cause.source}</span>
      </div>
      <p>{cause.evidence}</p>
      <p class="action"><strong>{$t('diag.whatToDo')}</strong> {cause.action}</p>
      {#if cause.actions?.length}
        <div class="actions">
          {#each cause.actions as action}
            <button class="vl-btn vl-btn-sm" class:danger={action.risk === 'destructive'} type="button"
              disabled={!!busy || (action.kind === 'api' && !isAdmin)}
              on:click={() => run(cause, action)}>
              {busy === `${cause.id}:${action.action}` ? $t('diag.checking') : action.label}
            </button>
          {/each}
        </div>
      {/if}
    </section>
  {/each}
{/if}

<style>
  p { margin: 0; font-size: 13px; overflow-wrap: anywhere; }
  .muted { font-size: 12px; color: var(--vl-text-muted); flex: 1 1 0; min-width: 120px; }
  .honest { display: flex; flex-direction: column; align-items: flex-start; gap: 6px; padding: 12px; margin-bottom: 10px; border: 1px dashed var(--vl-border-strong); border-radius: 10px; }
  .honest strong { font-size: 14px; }
  .honest p { color: var(--vl-text-muted); }
  .honest small { font-size: 12px; color: var(--vl-text-muted); }
  .outcome { border: 1px solid var(--vl-border); border-radius: 10px; padding: 10px; margin-bottom: 10px; }
  .status { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; margin-bottom: 12px; }
  .facts { border: 1px solid var(--vl-border); border-radius: 10px; padding: 10px; margin-bottom: 12px; }
  .facts h3 { margin: 0 0 8px; font-size: 13px; }
  .facts dl { margin: 0; display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 8px 14px; }
  .facts dt { font-size: 11px; color: var(--vl-text-muted); text-transform: uppercase; letter-spacing: .04em; }
  .facts dd { margin: 2px 0 0; font-size: 12px; overflow-wrap: anywhere; }
  .cause { border: 1px solid var(--vl-border); border-radius: 10px; padding: 10px; margin-bottom: 8px; display: flex; flex-direction: column; gap: 6px; }
  .cause.info { opacity: 0.85; }
  .cause-head { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; }
  .cause h3 { margin: 0; font-size: 14px; flex: 1 1 auto; }
  .cause p { color: var(--vl-text-muted); }
  .cause .action { color: var(--vl-text); }
  .sev { font-size: 11px; font-weight: 700; padding: 2px 8px; border-radius: 999px; border: 1px solid var(--vl-border); }
  .sev-critical, .sev-high { color: var(--vl-red); }
  .sev-medium { color: var(--vl-amber); }
  .sev-info { color: var(--vl-text-muted); }
  .source { font-size: 11px; color: var(--vl-text-muted); }
  .actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 2px; }
  .actions button { min-height: 44px; }
  .actions .danger { color: var(--vl-red); border-color: var(--vl-red); }
</style>
