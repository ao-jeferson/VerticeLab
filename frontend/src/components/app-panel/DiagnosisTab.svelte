<script>
  // Por que o app não responde: causas prováveis em ordem, com a ação sugerida. Só lê; não age sozinha.
  import { onMount } from 'svelte';
  import { api } from '../../lib/api.js';
  import { DIAGNOSIS_STATES, diagnosisSummary } from '../../lib/diagnosis.js';
  import Loading from '../Loading.svelte';
  export let app;

  let data = null, error = '', loading = false;
  $: tone = data ? DIAGNOSIS_STATES[data.state] ?? DIAGNOSIS_STATES.attention : null;

  async function load() {
    loading = true;
    try { data = await api(`/api/apps/${encodeURIComponent(app.id)}/diagnosis`); error = ''; }
    catch (e) { error = e.message; }
    loading = false;
  }
  onMount(load);
</script>

{#if error}
  <p class="error" role="alert">{error}</p>
{:else if !data}
  <Loading text="Verificando o app…" />
{:else}
  <div class="status">
    <span class="vl-badge vl-badge-{tone.tone}">{tone.label}</span>
    <p class="muted">{diagnosisSummary(data)}</p>
    <button class="vl-btn vl-btn-sm" type="button" disabled={loading} on:click={load}>{loading ? 'Verificando…' : 'Verificar de novo'}</button>
  </div>

  {#each data.causes as cause (cause.id)}
    <section class="cause" class:info={cause.level === 'info'}>
      <h3>{cause.title}</h3>
      <p>{cause.evidence}</p>
      <p class="action"><strong>O que fazer:</strong> {cause.action}</p>
    </section>
  {/each}
{/if}

<style>
  p { margin: 0; font-size: 13px; overflow-wrap: anywhere; }
  .muted { font-size: 12px; color: var(--vl-text-muted); flex: 1 1 0; min-width: 120px; }
  .error { color: var(--vl-red); }
  .status { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; margin-bottom: 12px; }
  .cause { border: 1px solid var(--vl-border); border-radius: 10px; padding: 10px; margin-bottom: 8px; display: flex; flex-direction: column; gap: 6px; }
  .cause.info { opacity: 0.85; }
  .cause h3 { margin: 0; font-size: 14px; }
  .cause p { color: var(--vl-text-muted); }
  .cause .action { color: var(--vl-text); }
</style>
