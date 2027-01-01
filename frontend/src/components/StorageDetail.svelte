<script>
  import Modal from './Modal.svelte';
  import { onDestroy } from 'svelte';
  import Loading from './Loading.svelte';
  import Progress from './Progress.svelte';
  import { system, smart, me } from '../lib/live.js';
  import { apiPost } from '../lib/api.js';
  import { formatWhen } from '../lib/versions.js';
  import { smartStatus, TEST_LABELS } from '../lib/host.js';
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
      asked = { ...asked, [name]: { text: `${TEST_LABELS[kind]} iniciado. O disco segue em uso, e o resultado aparece aqui.` } };
      smart.refresh();
    } catch (e) {
      asked = { ...asked, [name]: { text: e.message, failed: true } };
    }
  }

  const facts = (d, x) => [
    ['Tipo', d.type],
    ['Capacidade', d.size_gb != null ? `${d.size_gb} GB` : null],
    ['Temperatura', x?.temp_c != null ? `${x.temp_c} °C` : null],
    ['Tempo ligado', x?.power_on_hours != null ? `${x.power_on_hours} h` : null],
    ['Vezes ligado', x?.power_cycles],
    ['Desgaste', x?.wear_percent != null ? `${x.wear_percent}%` : null],
    ['Setores realocados', x?.reallocated],
    ['Setores pendentes', x?.pending],
    ['Setores sem correção', x?.uncorrectable],
    ['Erros de mídia', x?.media_errors],
    ['Número de série', x?.serial],
    ['Firmware', x?.firmware],
  ].filter(([, v]) => v != null && v !== '');
</script>

<Modal title="Armazenamento" {onClose}>
  {#if error}<p class="note">{error} A ocupação pode estar desatualizada.</p>{/if}
  {#each disks as d (d.device)}
    {@const pool = d.type === 'Pool ZFS'}
    {@const x = pool ? null : smartOf(d.device)}
    {@const [color, label] = smartStatus(x)}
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
            {v.percent != null ? `${v.used_gb} de ${v.total_gb} GB` : loading ? 'Lendo a ocupação…' : 'Ocupação indisponível'}{v.read_only ? ' · somente leitura' : ''}{v.disks?.length > 1 ? ` · dividido entre ${v.disks.join(', ')}` : ''}
          </small>
        </div>
      {:else}
        <p class="note">Sem volume montado. Pode estar livre ou fazer parte de um conjunto, como ZFS.</p>
      {/each}

      <dl>
        {#each facts(d, x) as [k, v]}<div><dt>{k}</dt><dd>{v}</dd></div>{/each}
      </dl>

      {#if x?.state === 'unsupported'}
        <p class="note">Este disco não oferece SMART. É o normal em discos virtuais e em alguns adaptadores USB.</p>
      {:else if x?.state === 'standby'}
        <p class="note">O disco está em repouso e não foi acordado para a leitura.</p>
      {/if}

      {#if x?.changes?.length}
        <ul class="changes" aria-label="Mudanças registradas no SMART">
          {#each x.changes as c}<li class:worse={c.worse}>{formatWhen(c.time)}: {c.text}</li>{/each}
        </ul>
      {/if}

      {#if x?.test?.running}
        <p class="note">Teste SMART em andamento. O disco segue em uso.</p>
        <Progress value={x.test.progress} label={`Teste SMART em ${d.device}`} />
      {:else if x?.test?.available}
        <p class="note">
          {#if x.test.last}Último teste, com {x.test.last.hours} h de uso: {x.test.last.passed ? 'concluído sem erros' : x.test.last.detail || 'não concluído'}.{:else}Nenhum teste SMART registrado.{/if}
        </p>
        {#if isAdmin}
          <div class="actions">
            {#each Object.entries(TEST_LABELS) as [kind, text]}
              <button type="button" class="vl-btn" disabled={asked[d.device]?.busy} on:click={() => startTest(d.device, kind)}>{text}</button>
            {/each}
          </div>
        {/if}
      {/if}
      {#if asked[d.device]?.text}<p class="note" class:failed={asked[d.device].failed} role="status">{asked[d.device].text}</p>{/if}
    </section>
  {:else}
    {#if $system.loading}<Loading text="Lendo os discos…" />{:else}<p class="note">{$system.error ? `Não foi possível ler os discos: ${$system.error}` : 'Nenhum disco encontrado neste host.'}</p>{/if}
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
