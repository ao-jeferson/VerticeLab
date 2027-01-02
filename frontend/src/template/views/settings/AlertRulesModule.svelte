<script>
  import { t, locale } from '../../../lib/i18n.js';
  // Quando o painel avisa: limites, espera, horário de silêncio e apps silenciados.
  import { onMount } from 'svelte';
  import { BellOff, Save, SlidersHorizontal } from 'lucide-svelte';
  import { api, apiPost } from '../../../lib/api.js';
  import { KIND_LABELS, muteApp } from '../../../lib/alerts.js';
  import { alerts, containers, installedApps, me } from '../../../lib/live.js';
  import { formatWhen } from '../../../lib/versions.js';
  import Loading from '../../../components/Loading.svelte';

  export let onError = () => {};
  export let onInfo = () => {};

  $: LIMITS = { disk: [$t('alert.above'), $t('cfg.alert.usagePct')], memory: [$t('alert.above'), $t('cfg.alert.usagePct')], temp: [$t('alert.above'), '°C'] };
  $: PERIODS = [[0, $t('alert.noLimit')], [1, $t('alert.h1')], [8, $t('alert.h8')], [24, $t('alert.d1')], [168, $t('alert.d7')]];
  const here = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';

  let cfg = null;
  let busy = '';
  let app = '';
  let hours = 0;

  $: isAdmin = $me.data?.role === 'admin';
  $: mutedNames = (cfg?.muted ?? []).map((m) => m.app);
  $: choices = [...new Set([
    ...($installedApps.data ?? []).filter((a) => a.containers.length).map((a) => (a.platform ? 'verticelab' : a.id)),
    ...($containers.data?.containers ?? []).map((c) => c.name),
  ])].filter((id) => id && !mutedNames.includes(id)).sort();

  onMount(async () => {
    try { cfg = await api('/api/alerts/settings'); } catch (e) { onError(e.message); }
  });

  async function run(name, action, message) {
    busy = name;
    onError('');
    try { await action(); onInfo(message); } catch (e) { onInfo(''); onError(e.message); }
    busy = '';
  }

  const save = () => run('save', async () => {
    const { limits, enabled, wait_minutes, repeat_hours, quiet } = cfg;
    // O horário é o de quem está configurando: o servidor pode estar em outro fuso.
    const saved = await apiPost('/api/alerts/settings', { limits, enabled, wait_minutes, repeat_hours, quiet: { ...quiet, timezone: here } }, 'PUT');
    cfg = saved;
    alerts.refresh();
  }, $t('alert.saved'));

  // Só a lista de silenciados muda: o resto do formulário pode ter edição ainda não salva.
  const mute = (name, on, period = 0) => run('mute', async () => {
    const { muted } = await muteApp(name, on, period);
    cfg.muted = muted;
    app = '';
  }, on ? $t('cfg.alert.mutedMsg').replace('{name}', name) : $t('cfg.alert.unmutedMsg').replace('{name}', name));
</script>

<div class="panel vl-glass">
  <h3><SlidersHorizontal size={16} /> {$t('alert.when')}</h3>
  {#if !cfg}
    <Loading text={$t('alert.loading')} />
  {:else}
    <form on:submit|preventDefault={save}>
      <fieldset disabled={!isAdmin || !!busy}>
        <div class="kinds">
          {#each Object.entries(KIND_LABELS) as [kind, labelKey] (kind)}
            <div class="kind">
              <label class="vl-switch"><input type="checkbox" bind:checked={cfg.enabled[kind]} /> {$t(labelKey)}</label>
              {#if LIMITS[kind]}
                <label class="limit" class:off={!cfg.enabled[kind]}>{LIMITS[kind][0]}
                  <input class="vl-input num" type="number" required min={cfg.ranges[kind][0]} max={cfg.ranges[kind][1]} bind:value={cfg.limits[kind]} /> {LIMITS[kind][1]}
                </label>
              {/if}
            </div>
          {/each}
        </div>

        <div class="grid">
          <label class="field">{$t('cfg.alert.waitMinutes')}
            <input class="vl-input" type="number" required min="0" max="60" bind:value={cfg.wait_minutes} />
            <small>{$t('alert.graceHelp')}</small>
          </label>
          <label class="field">{$t('cfg.alert.repeatHours')}
            <input class="vl-input" type="number" required min="0" max="168" bind:value={cfg.repeat_hours} />
            <small>{$t('alert.repeatHelp')}</small>
          </label>
          <div class="field">
            <label class="vl-switch"><input type="checkbox" bind:checked={cfg.quiet.enabled} /> {$t('alert.quiet')}</label>
            <div class="times">
              <input class="vl-input" type="time" required aria-label={$t('alert.quietStart')} disabled={!cfg.quiet.enabled} bind:value={cfg.quiet.start} />
              {$t('cfg.alert.until')}
              <input class="vl-input" type="time" required aria-label={$t('alert.quietEnd')} disabled={!cfg.quiet.enabled} bind:value={cfg.quiet.end} />
            </div>
            <small>{$t('cfg.alert.quietNote').replace('{zone}', here)}</small>
          </div>
        </div>
        {#if isAdmin}<button class="vl-btn vl-btn-primary vl-btn-sm save">{#if busy === 'save'}<Loading inline />{:else}<Save size={14} />{/if} {$t('cfg.alert.saveRules')}</button>
        {:else}<p class="muted">{$t('alert.adminOnly')}</p>{/if}
      </fieldset>
    </form>

    <h4><BellOff size={14} /> {$t('alert.muted')}</h4>
    {#each cfg.muted as m (m.app)}
      <div class="muted-app">
        <span><strong>{m.app}</strong> <small>{m.until ? $t('cfg.alert.mutedUntil').replace('{when}', formatWhen(m.until, undefined, false, $locale)) : $t('cfg.alert.noDeadline')}</small></span>
        {#if isAdmin}<button type="button" class="vl-btn vl-btn-sm" disabled={!!busy} on:click={() => mute(m.app, false)}>{$t('alert.unmute')}</button>{/if}
      </div>
    {:else}
      <p class="muted">{$t('alert.noneMuted')}</p>
    {/each}
    {#if isAdmin}
      <form class="add" on:submit|preventDefault={() => mute(app, true, hours)}>
        <select class="vl-input" aria-label={$t('alert.appToMute')} required bind:value={app}>
          <option value="">{choices.length ? $t('alert.chooseApp') : $t('cfg.alert.loadingApps')}</option>
          {#each choices as id}<option value={id}>{id}</option>{/each}
        </select>
        <select class="vl-input" aria-label={$t('alert.howLong')} bind:value={hours}>
          {#each PERIODS as [value, label]}<option {value}>{label}</option>{/each}
        </select>
        <button class="vl-btn vl-btn-sm" disabled={!app || !!busy}>{$t('alert.mute')}</button>
      </form>
    {/if}
  {/if}
</div>

<style>
  .panel { display: flex; flex-direction: column; gap: 14px; padding: 18px; border-radius: var(--vl-radius-lg); }
  h3, h4 { display: flex; align-items: center; gap: 8px; margin: 0; font-size: 15px; }
  h4 { margin-top: 6px; font-size: 14px; }
  fieldset { display: flex; flex-direction: column; gap: 20px; margin: 0; padding: 0; border: 0; min-width: 0; }
  .kinds { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 260px), 1fr)); gap: 14px 24px; }
  .kind, .field { display: flex; flex-direction: column; gap: 8px; min-width: 0; font-size: 13px; }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 260px), 1fr)); gap: 18px 24px; }
  .limit, .times { display: flex; align-items: center; gap: 8px; font-size: 13px; color: var(--vl-text-muted); }
  .limit.off { opacity: 0.6; }
  .num { width: 76px; }
  small, .muted { margin: 0; font-size: 12px; color: var(--vl-text-muted); }
  .muted { font-size: 13px; }
  .save { align-self: flex-start; }
  .muted-app { display: flex; align-items: center; justify-content: space-between; gap: 12px; font-size: 13px; overflow-wrap: anywhere; }
  .add { display: flex; flex-wrap: wrap; gap: 8px; }
  .add select { flex: 1 1 150px; max-width: 260px; }
</style>
