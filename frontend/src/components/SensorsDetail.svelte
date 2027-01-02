<script>
  import Modal from './Modal.svelte';
  import Loading from './Loading.svelte';
  import { sensors } from '../lib/live.js';
  import { groupSensors, tempLevel, sensorLabel } from '../lib/host.js';
  import { t } from '../lib/i18n.js';
  export let onClose;
  $: groups = groupSensors($sensors.data?.sensors ?? [], {
    cpu: $t('op.sensorKind.cpu'), disk: $t('op.sensorKind.disk'), memory: $t('op.sensorKind.memory'),
    gpu: $t('op.sensorKind.gpu'), other: $t('op.sensorKind.other'),
  });
</script>

<Modal title={$t('op.sensorsTitle')} {onClose}>
  {#if $sensors.loading}
    <Loading text={$t('op.readingSensors')} />
  {:else if $sensors.error}
    <p class="muted">{$t('op.sensorsReadError').replace('{error}', $sensors.error)}</p>
  {:else if !groups.length}
    <p class="muted">{$t('op.noTempInfo')}</p>
  {:else}
    {#if !groups.some((g) => g.kind === 'cpu')}
      <p class="muted">{$t('op.cpuNoTemp')}</p>
    {/if}
    {#each groups as g}
      <h3>{g.title}</h3>
      {#each g.sources as src}
        <div class="src">
          <div class="name">{src.name}</div>
          {#each src.items as s}
            <div class="row">
              <span class="vl-dot vl-dot-{tempLevel(s)}"></span>
              <span>{sensorLabel(s, src.items.length, { sensor: $t('op.sensorName'), temperature: $t('op.sensorTemperature') })}</span>
              {#if s.crit_c ?? s.max_c}<small>{$t('op.sensorLimit').replace('{value}', s.crit_c ?? s.max_c)}</small>{/if}
              <strong>{s.temp_c} °C</strong>
            </div>
          {/each}
        </div>
      {/each}
    {/each}
    <p class="muted">{$t('op.sensorsRefresh')}</p>
  {/if}
</Modal>

<style>
  h3 { margin: 16px 0 8px; font-size: 12px; font-weight: 600; color: var(--vl-text-muted); }
  h3:first-child { margin-top: 0; }
  .src { padding: 10px 12px; border: 1px solid var(--vl-border); border-radius: 10px; margin-bottom: 8px; }
  .name { font-size: 13px; font-weight: 600; margin-bottom: 4px; overflow-wrap: anywhere; }
  .row { display: flex; align-items: center; gap: 8px; padding: 4px 0; font-size: 13px; }
  .row strong { min-width: 64px; text-align: right; font-variant-numeric: tabular-nums; }
  .row small { margin-left: auto; color: var(--vl-text-dim); }
  .row small + strong { margin-left: 0; }
  .row strong { margin-left: auto; }
  .muted { margin: 8px 0 0; font-size: 13px; color: var(--vl-text-muted); }
</style>
