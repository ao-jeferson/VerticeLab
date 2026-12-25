<script>
  import Modal from './Modal.svelte';
  import Loading from './Loading.svelte';
  import { sensors } from '../lib/live.js';
  import { groupSensors, tempLevel, sensorLabel } from '../lib/host.js';
  export let onClose;
  $: groups = groupSensors($sensors.data?.sensors ?? []);
</script>

<Modal title="Sensores de temperatura" {onClose}>
  {#if $sensors.loading}
    <Loading text="Lendo os sensores…" />
  {:else if $sensors.error}
    <p class="muted">Não foi possível ler os sensores: {$sensors.error}</p>
  {:else if !groups.length}
    <p class="muted">Este host não informa temperatura. É o normal em máquinas virtuais, porque os sensores ficam no computador que as hospeda.</p>
  {:else}
    {#if !groups.some((g) => g.kind === 'cpu')}
      <p class="muted">O processador deste host não informa temperatura.</p>
    {/if}
    {#each groups as g}
      <h3>{g.title}</h3>
      {#each g.sources as src}
        <div class="src">
          <div class="name">{src.name}</div>
          {#each src.items as s}
            <div class="row">
              <span class="vl-dot vl-dot-{tempLevel(s)}"></span>
              <span>{sensorLabel(s, src.items.length)}</span>
              {#if s.crit_c ?? s.max_c}<small>limite {s.crit_c ?? s.max_c} °C</small>{/if}
              <strong>{s.temp_c} °C</strong>
            </div>
          {/each}
        </div>
      {/each}
    {/each}
    <p class="muted">Atualiza a cada 5 segundos.</p>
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
