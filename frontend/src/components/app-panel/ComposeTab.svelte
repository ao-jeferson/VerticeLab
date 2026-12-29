<script>
  // YAML do app: edita o docker-compose.yml publicado. Confere no servidor antes; só aplica o que passou na conferência.
  // Aplicar publica pelo Git e manda ao Komodo, o mesmo caminho da Loja com o YAML à mão.
  import { onMount } from 'svelte';
  import { api, apiPost } from '../../lib/api.js';
  import { containers } from '../../lib/live.js';
  import Loading from '../Loading.svelte';
  export let app;

  let original = '', text = '', port = 80, error = '';
  let loading = true, busy = '', message = '', failed = false, repaired = false;
  let checked = null; // resultado da última conferência e o texto que ela viu
  let checkedText = '';

  $: dirty = text !== original;
  $: fresh = checked !== null && checkedText === text;
  $: canApply = fresh && checked.errors.length === 0 && !busy;

  onMount(load);

  async function load() {
    loading = true; error = '';
    try {
      const data = await api(`/api/apps/${encodeURIComponent(app.id)}/compose`);
      original = data.compose; text = data.compose; port = data.port;
      checked = null; checkedText = '';
    } catch (e) { error = e.message; }
    loading = false;
  }

  // Corpo de /api/publish e /api/publish/preview com o YAML à mão (PublishRequest em app/main.py).
  const payload = () => ({
    app_id: app.id,
    image: '',
    port,
    auth_mode: 'auth',
    custom_compose: text,
  });

  async function check() {
    busy = 'check'; message = ''; failed = false;
    try {
      const r = await apiPost(`/api/publish/preview`, payload());
      // O servidor devolve o YAML já refeito (quebras de linha coladas). Ele substitui o texto para a pessoa ver o que vai ser aplicado.
      repaired = !!r.compose && r.compose !== text;
      if (repaired) text = r.compose;
      checked = r;
      checkedText = text;
    } catch (e) { message = e.message; failed = true; }
    busy = '';
  }

  async function apply() {
    busy = 'apply'; message = ''; failed = false;
    try {
      const r = await apiPost(`/api/publish`, payload());
      message = r.message || `${app.id} publicado.`;
      original = text; checked = null; checkedText = ''; repaired = false;
      containers.refresh();
    } catch (e) { message = e.message; failed = true; }
    busy = '';
  }

  const where = (item) => (item.line ? `Linha ${item.line}: ` : '');
</script>

{#if loading}
  <Loading inline text="Lendo o YAML do app…" />
{:else if error}
  <p class="failed" role="alert">{error}</p>
{:else}
  <label class="field">
    <span>docker-compose.yml de {app.id}</span>
    <textarea
      spellcheck="false"
      bind:value={text}
      disabled={!!busy}
      rows="18"
      wrap="off"
      aria-describedby="compose-hint"
    ></textarea>
  </label>
  <p id="compose-hint" class="hint">
    Confira antes de aplicar. Aplicar grava o arquivo no Git e manda o app ao Komodo. Se o YAML não tiver o que o painel precisa (rota, rede, pastas de dados), o app pode sair do ar ou perder dados.
  </p>

  {#if repaired}
    <p class="warn" role="status">Juntei linhas quebradas no YAML colado. Confira o texto acima antes de aplicar.</p>
  {/if}
  {#if checked}
    {#if checked.errors.length}
      <ul class="issues errors" role="alert">
        {#each checked.errors as item}<li>{where(item)}{item.message}</li>{/each}
      </ul>
    {/if}
    {#if checked.warnings.length}
      <ul class="issues warnings">
        {#each checked.warnings as item}<li>{where(item)}{item.message}</li>{/each}
      </ul>
    {/if}
    {#if !checked.errors.length && !checked.warnings.length}
      <p class="ok" role="status">Conferido. Sem erros nem avisos.</p>
    {/if}
    {#if checked.data_warning?.message}<p class="warn">{checked.data_warning.message}</p>{/if}
    {#if checked.changes?.length}
      <div class="changes" aria-label="O que muda em relação à versão gravada">
        <p>O que muda em relação à versão gravada no Git:</p>
        <ul>{#each checked.changes as item}<li>{item}</li>{/each}</ul>
      </div>
    {:else if !checked.errors.length}
      <p class="hint">Sem diferença em relação à versão gravada no Git (ou app novo).</p>
    {/if}
  {/if}

  <div class="actions">
    <button type="button" class="vl-btn" disabled={!!busy || !dirty && !checked} on:click={check}>
      {#if busy === 'check'}<Loading inline text="Conferindo…" />{:else}Conferir{/if}
    </button>
    <button type="button" class="vl-btn primary" disabled={!canApply || (!dirty && !checked)} on:click={apply}>
      {#if busy === 'apply'}<Loading inline text="Aplicando…" />{:else}Aplicar{/if}
    </button>
    <button type="button" class="vl-btn" disabled={!!busy || !dirty} on:click={() => { text = original; checked = null; checkedText = ''; }}>
      Desfazer edição
    </button>
  </div>
  {#if dirty && !fresh}<p class="hint">Confira o YAML antes de aplicar.</p>{/if}
  {#if message}<p class:failed role={failed ? 'alert' : 'status'}>{message}</p>{/if}
{/if}

<style>
  .field { display: grid; gap: 6px; }
  .field span { font-size: 13px; color: var(--vl-muted); }
  textarea {
    width: 100%; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 13px;
    background: var(--vl-surface); color: var(--vl-text); border: 1px solid var(--vl-border); border-radius: 8px; padding: 10px;
    box-sizing: border-box; resize: vertical;
  }
  .hint { font-size: 13px; color: var(--vl-muted); margin: 8px 0; }
  .issues { margin: 8px 0; padding-left: 18px; font-size: 13px; }
  .issues.errors { color: var(--vl-red); }
  .issues.warnings { color: var(--vl-amber, var(--vl-muted)); }
  .ok { color: var(--vl-green); font-size: 13px; }
  .warn { font-size: 13px; color: var(--vl-amber, var(--vl-muted)); }
  .actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }
  p { margin: 8px 0 0; font-size: 13px; color: var(--vl-green); overflow-wrap: anywhere; }
  p.failed { color: var(--vl-red); }
</style>
