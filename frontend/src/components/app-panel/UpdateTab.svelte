<script>
  // Atualização de um app: versão nova, atualizar com backup antes, automático e ignorar.
  import { onDestroy, onMount } from 'svelte';
  import { ArrowUpCircle } from 'lucide-svelte';
  import { api, apiPost } from '../../lib/api.js';
  import { appBackups, appUpdates, containers } from '../../lib/live.js';
  import { downloadText, lastResult, targets, updateState } from '../../lib/updates.js';
  import { formatWhen } from '../../lib/versions.js';
  import Loading from '../Loading.svelte';
  export let app;

  const base = `/api/app-updates/${encodeURIComponent(app.id)}`;
  let data = null, error = '', actionError = '', busy = '', acceptLoss = false;
  let timer, alive = true;
  onDestroy(() => { alive = false; clearTimeout(timer); });

  $: job = data?.job?.app === app.id ? data.job : null;
  $: waiting = Boolean(job) || Boolean(data?.queue?.includes(app.id));
  $: state = data && updateState(data);
  $: result = data && lastResult(data.last);
  $: minor = data ? targets(data.services) : [];
  $: major = data ? targets(data.services, true) : [];
  $: unread = data ? data.services.filter((s) => s.error) : [];
  $: blocked = Boolean(busy) || waiting || (data?.unsafe.length > 0 && !acceptLoss);

  async function load() {
    try { data = await api(base); error = ''; }
    catch (e) { error = e.message; }
    follow();
  }

  // Durante a operação só o andamento é consultado. Ao terminar, lê tudo de novo.
  function follow() {
    clearTimeout(timer);
    if (!alive || (!data?.job && !data?.queue?.length)) return;
    timer = setTimeout(async () => {
      const before = waiting;
      try { data = { ...data, ...await api('/api/app-backups/status') }; } catch { /* tenta de novo no próximo ciclo */ }
      if (before && data.job?.app !== app.id && !data.queue.includes(app.id)) {
        for (const store of [appBackups, appUpdates, containers]) store.refresh();
        return load();
      }
      follow();
    }, 2000);
  }

  async function act(name, path, body, method) {
    busy = name; actionError = '';
    try { await apiPost(`${base}${path}`, body, method); await load(); appUpdates.refresh(); }
    catch (e) { actionError = e.message; }
    busy = '';
  }

  const run = (isMajor) => act('run', '/run', { major: isMajor, accept_data_loss: acceptLoss });
  const options = (values) => act('options', '', values, 'PUT');
  onMount(load);
</script>

{#if error}
  <p class="error" role="alert">{error}</p>
{:else if !data}
  <Loading text="Procurando versão nova…" />
{:else}
  <div class="status">
    <span class="vl-badge vl-badge-{state.tone}">{state.label}</span>
    <p class="muted">{data.checked_at ? `Verificado em ${formatWhen(new Date(data.checked_at * 1000).toISOString())}.` : 'Ainda não verificado.'}</p>
    <button class="vl-btn vl-btn-sm" type="button" disabled={Boolean(busy) || waiting} on:click={() => act('check', '/check', {})}>{busy === 'check' ? 'Verificando…' : 'Verificar agora'}</button>
  </div>

  {#if waiting}<Loading inline text={job ? `${job.kind === 'update' ? 'Atualização' : job.kind === 'restore' ? 'Restauração' : 'Backup'}: ${job.phase}…` : 'Na fila, esperando outra operação…'} />{/if}
  {#if result && !waiting}<div class="vl-alert vl-alert-{result.tone}" role="status">{result.text}</div>{/if}

  {#each data.unsafe as u (u.service)}
    <div class="vl-alert vl-alert-red" role="alert">
      <strong>Atualizar apaga dados deste app.</strong> {u.service} grava dentro do container, por exemplo em <code>{u.files[0]}</code>. Copie antes o que importa.
      {#if minor.length || major.length}<label class="check"><input type="checkbox" bind:checked={acceptLoss} disabled={waiting} /> Atualizar mesmo assim e perder esses dados</label>{/if}
    </div>
  {/each}

  {#if minor.length}
    <section>
      <h3>Versão nova</h3>
      <ul>{#each minor as t (t.name)}<li><strong>{t.name}</strong><span>{t.text}</span></li>{/each}</ul>
      {#if data.failed_before}<p class="warn">Esta versão já falhou aqui, e o app voltou à anterior.</p>{/if}
      <div class="row">
        <button class="vl-btn vl-btn-primary" type="button" disabled={blocked} on:click={() => run(false)}><ArrowUpCircle size={14} /> Atualizar</button>
        <button class="vl-btn" type="button" disabled={Boolean(busy) || waiting} on:click={() => options({ ignore: !data.ignored })}>{data.ignored ? 'Voltar a avisar' : 'Ignorar esta versão'}</button>
      </div>
      <p class="muted">O painel baixa a imagem, faz um backup, troca a versão e confere se o app abre. Se não abrir, a versão e os dados de antes voltam sozinhos. {downloadText(minor)}</p>
    </section>
  {/if}

  {#if major.length}
    <section>
      <h3>Próxima versão principal</h3>
      <ul>{#each major as t (t.name)}<li><strong>{t.name}</strong><span>{t.text}</span></li>{/each}</ul>
      <div class="row">
        <button class="vl-btn" type="button" disabled={blocked} on:click={() => run(true)}><ArrowUpCircle size={14} /> Atualizar para a versão principal</button>
        {#if !minor.length}<button class="vl-btn" type="button" disabled={Boolean(busy) || waiting} on:click={() => options({ ignore: !data.ignored })}>{data.ignored ? 'Voltar a avisar' : 'Ignorar esta versão'}</button>{/if}
      </div>
      <p class="muted">Pode mudar configurações e funções. Leia antes as notas da versão no site do app. {downloadText(major)}</p>
    </section>
  {/if}

  {#if unread.length}
    <h3>Sem verificação</h3>
    <ul>{#each unread as s (s.service)}<li><strong>{s.service}</strong><span>{s.error}</span></li>{/each}</ul>
  {/if}

  <h3>Automático</h3>
  <label class="check"><input type="checkbox" checked={data.auto} disabled={Boolean(busy)} on:change={(e) => options({ auto: e.currentTarget.checked })} /> Atualizar este app sozinho</label>
  <p class="muted">Todo dia a partir das {String(data.hour).padStart(2, '0')}:00, o horário dos backups. Não muda de versão principal nem repete uma versão que falhou.{data.unsafe.length ? ' Enquanto houver dados dentro do container, não atualiza.' : ''}</p>
  {#if actionError}<p class="error" role="alert">{actionError}</p>{/if}
{/if}

<style>
  p { margin: 0; font-size: 13px; overflow-wrap: anywhere; }
  .muted { font-size: 12px; color: var(--vl-text-muted); }
  .error { color: var(--vl-red); }
  .warn { color: var(--vl-amber); margin-bottom: 10px; }
  .status { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; margin-bottom: 12px; }
  .status p { flex: 1 1 0; min-width: 120px; }
  .vl-alert { margin: 10px 0; font-size: 13px; overflow-wrap: anywhere; }
  h3 { margin: 22px 0 10px; font-size: 14px; }
  ul { list-style: none; margin: 0 0 12px; padding: 0; display: flex; flex-direction: column; gap: 8px; }
  li { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 4px 12px; padding: 10px; border: 1px solid var(--vl-border); border-radius: 10px; font-size: 13px; overflow-wrap: anywhere; }
  li span { color: var(--vl-text-muted); }
  .row { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 10px; }
  .check { display: flex; align-items: center; gap: 8px; margin: 8px 0; font-size: 13px; }
</style>
