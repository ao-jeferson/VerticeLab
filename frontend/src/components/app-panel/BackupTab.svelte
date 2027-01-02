<script>
  // Backup dos dados de um app: situação, agenda, pastas, cópias guardadas e restauração.
  import { onDestroy, onMount } from 'svelte';
  import { t, locale } from '../../lib/i18n.js';
  import { DatabaseBackup } from 'lucide-svelte';
  import { api, apiPost } from '../../lib/api.js';
  import { appBackups, containers } from '../../lib/live.js';
  import { backupState, formatSize, FREQUENCIES, isOtherVersion, othersPaused, reasonLabel } from '../../lib/backup.js';
  import { formatWhen } from '../../lib/versions.js';
  import Loading from '../Loading.svelte';
  import Progress from '../Progress.svelte';
  import PasswordDialog from '../PasswordDialog.svelte';
  export let app;

  const base = `/api/app-backups/apps/${encodeURIComponent(app.id)}`;
  let data = null, sizes = {}, error = '', actionError = '';
  let restoring = null, withVersion = false, busy = false, restoreError = '';
  let timer, alive = true, top;
  onDestroy(() => { alive = false; clearTimeout(timer); });

  $: job = data?.job?.app === data?.app ? data?.job : null;
  $: waiting = Boolean(job) || data?.queue?.includes(data.app);
  $: state = data && ($locale, backupState(data));
  $: recent = data?.restored && Date.now() - Date.parse(data.restored.at) < 24 * 3600 * 1000;
  $: others = data ? othersPaused(data) : [];

  async function load() {
    try { data = await api(base); error = ''; }
    catch (e) { error = e.status === 404 ? 'Este app não tem containers neste servidor.' : 'Não foi possível ler o backup deste app.'; }
    follow();
  }

  // Durante a operação só o andamento é consultado. Ao terminar, lê tudo de novo.
  function follow() {
    clearTimeout(timer);
    if (!alive || !data?.job && !data?.queue?.length) return;
    timer = setTimeout(async () => {
      const before = waiting;
      try { data = { ...data, ...await api('/api/app-backups/status') }; } catch { /* tenta de novo no próximo ciclo */ }
      if (before && data.job?.app !== data.app && !data.queue.includes(data.app)) {
        appBackups.refresh();
        containers.refresh();
        return load();
      }
      follow();
    }, 2000);
  }

  async function act(fn) {
    busy = true; actionError = '';
    try { await fn(); await load(); appBackups.refresh(); }
    catch (e) { actionError = e.message; }
    busy = false;
  }

  const run = () => act(() => apiPost(`${base}/run`, {}));
  const schedule = (frequency) => act(() => apiPost(base, { frequency }, 'PUT'));
  function toggle(folder) {
    const folders = Object.fromEntries(data.folders.filter((f) => !f.blocked).map((f) => [f.path, f === folder ? !f.included : f.included]));
    return act(() => apiPost(base, { folders }, 'PUT'));
  }
  // Mídia: a pasta ganha um repositório próprio, copiado à parte. Pelo menos uma pasta comum continua no principal.
  $: mediaKeys = data?.media?.keys ?? [];
  $: isMedia = (f) => mediaKeys.includes(f.key);
  $: mediaOn = mediaKeys.length > 0;
  function toggleMedia(folder) {
    const media = Object.fromEntries(data.folders.filter((f) => f.included && !f.blocked).map((f) => [f.path, f === folder ? !isMedia(f) : isMedia(f)]));
    return act(() => apiPost(base, { media }, 'PUT'));
  }
  const toggleExterno = () => act(() => apiPost(base, { externo: !data.media.externo }, 'PUT'));

  async function restore(password) {
    busy = true; restoreError = '';
    try {
      await apiPost(`${base}/restore`, { password, snapshot: restoring.id, with_version: withVersion });
      restoring = null;
      await load();
      top?.scrollIntoView({ block: 'start' }); // O andamento aparece no começo da aba.
    } catch (e) { restoreError = e.message; }
    busy = false;
  }

  const otherVersion = (s) => isOtherVersion(s.info, data);
  function ask(s) { restoring = s; withVersion = otherVersion(s); restoreError = ''; }

  const place = (f) => f.kind === 'volume' ? (f.anonymous ? 'Volume sem nome' : `Volume ${f.source}`) : f.path;

  onMount(async () => {
    await load();
    try { sizes = (await api(`${base}/sizes`)).sizes; } catch { /* a lista funciona sem os tamanhos */ }
  });
</script>

{#if error}
  <p class="error" role="alert">{error}</p>
{:else if !data}
  <Loading text="Lendo o backup…" />
{:else}
  <div class="status" bind:this={top}>
    <span class="vl-badge vl-badge-{state.tone}">{state.label}</span>
    <p>{state.detail}</p>
  </div>

  {#each data.unsafe as u (u.service)}
    <div class="vl-alert vl-alert-red" role="alert">
      <strong>Há dados fora do alcance do backup.</strong> {u.service} grava dentro do container, por exemplo em <code>{u.files[0]}</code>. Isso não é copiado e some quando o app é atualizado ou recriado.
    </div>
  {/each}
  {#if data.pinned?.length}
    <p class="muted" role="status">
      <strong>A versão deste app está fixa.</strong> {data.pinned.join(', ')} usa uma imagem exata, como acontece depois de restaurar com a versão antiga ou de atualizar pelo painel. Reinstalar o app não troca a versão: para isso, use a aba Atualização.
    </p>
  {/if}
  {#if data.same_disk}
    <div class="vl-alert vl-alert-amber">As cópias ficam em <code>{data.location}</code>, no mesmo disco do app. Servem para voltar atrás, mas não protegem se o disco falhar.</div>
  {/if}
  {#if recent && !waiting}
    <div class="vl-alert vl-alert-{{ ok: 'green', warning: 'amber', failed: 'red' }[data.restored.state]}" role="status">
      {#if data.restored.state === 'failed'}Restauração de {formatWhen(data.restored.at)} falhou: {data.restored.message}.
      {:else}Dados de {formatWhen(data.restored.from)} restaurados em {formatWhen(data.restored.at)}.{data.restored.message ? ` Aviso: ${data.restored.message}.` : ''}{/if}
    </div>
  {/if}

  <div class="row">
    <button class="vl-btn vl-btn-primary" type="button" disabled={busy || waiting} on:click={run}><DatabaseBackup size={14} /> Fazer backup agora</button>
    <label class="freq">Agenda
      <select class="vl-input" value={data.frequency} disabled={busy} on:change={(e) => schedule(e.currentTarget.value)}>
        {#each FREQUENCIES as f (f.id)}<option value={f.id}>{$t(f.labelKey)}</option>{/each}
      </select>
    </label>
  </div>
  {#if waiting}
    <p class="muted" role="status">{job ? `${job.kind === 'restore' ? 'Restauração' : job.kind === 'update' ? 'Atualização' : 'Backup'}: ${job.phase}…` : 'Na fila, esperando outra operação…'}</p>
    <!-- Com porcentagem quando a etapa informa (download da imagem); sem ela, a barra só mostra que está andando. -->
    <Progress value={job?.percent ?? null} label="Andamento da operação" />
  {/if}
  {#if actionError}<p class="error" role="alert">{actionError}</p>{/if}
  <p class="muted">O app para por alguns instantes durante a cópia, para os dados saírem inteiros.{others.length ? ` Também param: ${others.join(', ')}, que usam as mesmas pastas.` : ''}</p>

  <h3>O que é copiado</h3>
  <ul>
    {#each data.folders as f (f.key)}
      <li>
        <label>
          <input type="checkbox" checked={f.included} disabled={busy || waiting || f.blocked} on:change={() => toggle(f)} />
          <span class="who">
            <strong>{place(f)}</strong>
            <small>{f.uses.map((u) => u.dest).join(', ')}</small>
            {#if f.shared_with.length}<small>Compartilhada com {f.shared_with.join(', ')}</small>{/if}
            {#if f.blocked}<small>Guarda os próprios backups, por isso não entra.</small>{/if}
          </span>
          {#if f.key in sizes}<small class="size">{formatSize(sizes[f.key])}</small>{/if}
        </label>
        {#if f.included && !f.blocked}
          <label class="media-choice">
            <input type="checkbox" checked={isMedia(f)} disabled={busy || waiting} on:change={() => toggleMedia(f)} />
            <span>É mídia: guardada em repositório próprio</span>
          </label>
        {/if}
      </li>
    {:else}
      <li class="muted">Este app não usa pastas do servidor.</li>
    {/each}
  </ul>

  {#if mediaOn}
    <h3>Mídia no destino externo</h3>
    <label>
      <input type="checkbox" checked={data.media.externo} disabled={busy || waiting} on:change={toggleExterno} />
      <span>Levar a mídia ao destino externo</span>
    </label>
    {#if !data.media.externo}
      <p class="warning" role="status">A mídia deste app fica fora do destino externo. Uma cópia que já esteja lá fica como está{data.media.externo_em ? `, de ${formatWhen(data.media.externo_em)}` : ''}.</p>
    {:else if data.media.externo_em}
      <p class="muted">Última cópia da mídia no destino externo: {formatWhen(data.media.externo_em)}.</p>
    {/if}
  {/if}

  <h3>Cópias guardadas</h3>
  {#if data.error}<p class="error" role="alert">{data.error}</p>{/if}
  <ul>
    {#each data.snapshots as s (s.id)}
      <li class="copy">
        <span class="who"><strong>{formatWhen(s.at)}</strong><small>{reasonLabel(s)} · {formatSize(s.size)}{otherVersion(s) ? ' · outra versão do app' : ''}</small></span>
        <button class="vl-btn vl-btn-sm" type="button" disabled={busy || waiting} aria-label={`Restaurar a cópia de ${formatWhen(s.at)}`} on:click={() => ask(s)}>Restaurar</button>
      </li>
    {:else}
      {#if !data.error}<li class="muted">Nenhuma cópia ainda.</li>{/if}
    {/each}
  </ul>
{/if}

{#if restoring}
  <PasswordDialog
    title={`Restaurar ${data.app}`}
    text={`Os dados atuais serão trocados pelos de ${formatWhen(restoring.at)}. O que foi gravado depois disso sai do app, mas o painel guarda antes uma cópia do estado atual. O app fica parado até terminar${others.length ? `, junto com ${others.join(', ')}` : ''}.`}
    button="Restaurar" {busy} error={restoreError} onConfirm={restore} onCancel={() => (restoring = null)}>
    {#if otherVersion(restoring)}
      <label class="check"><input type="checkbox" bind:checked={withVersion} disabled={busy} /> Voltar também para a versão do app daquela data</label>
      {#if withVersion}
        <p class="muted">O app fica na imagem daquela data. Para ir a uma versão mais nova, use depois a aba Atualização.</p>
      {:else}
        <p class="muted">A versão atual vai abrir dados de outra versão. Alguns apps não aceitam isso.</p>
      {/if}
    {/if}
  </PasswordDialog>
{/if}

<style>
  p { margin: 0; font-size: 13px; overflow-wrap: anywhere; }
  .muted, small { font-size: 12px; color: var(--vl-text-muted); }
  .error { color: var(--vl-red); }
  .status { display: flex; align-items: center; gap: 10px; margin-bottom: 12px; }
  .vl-alert { margin-bottom: 10px; font-size: 13px; overflow-wrap: anywhere; }
  .row { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 10px; margin: 12px 0; }
  .row + .muted { margin-top: 0; }
  .freq { display: flex; align-items: center; gap: 8px; font-size: 13px; }
  .freq select { width: auto; }
  h3 { margin: 22px 0 10px; font-size: 14px; }
  ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; }
  li { padding: 10px; border: 1px solid var(--vl-border); border-radius: 10px; }
  li label, .copy { display: flex; align-items: center; gap: 10px; }
  .who { flex: 1 1 0; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
  .who strong { font-size: 13px; overflow-wrap: anywhere; }
  .size { white-space: nowrap; }
  .check { flex-direction: row; align-items: center; }
</style>
