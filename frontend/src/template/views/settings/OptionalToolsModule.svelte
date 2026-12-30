<script>
  // Ferramentas integradas opcionais: instalar ou remover depois, sem passar pelo assistente.
  import { api } from '../../../lib/api.js';
  import { OPTIONAL_TOOLS, installOptionalTools } from '../../../lib/optional-tools.js';
  import Loading from '../../../components/Loading.svelte';

  export let onError = () => {};
  export let onInfo = () => {};

  let installed = null;
  let selected = [];
  let busy = false;
  let message = '';

  async function load() {
    try {
      installed = Object.fromEntries(OPTIONAL_TOOLS.map((t) => [t.id, false]));
      for (const t of OPTIONAL_TOOLS) {
        const d = await api(`/api/catalog/${encodeURIComponent(t.id)}`).catch(() => null);
        installed[t.id] = !!d?.installed;
      }
    } catch (e) {
      onError(e.message);
    }
  }

  async function install() {
    if (busy || !selected.length) return;
    busy = true;
    message = 'Iniciando…';
    try {
      const res = await installOptionalTools(selected, { onStep: (id, step) => (message = `${id}: ${step}…`) });
      message = res.stopped
        ? `Parou em ${res.at}: ${res.stopped}.`
        : `Instaladas: ${res.done.filter((d) => d.state === 'instalado').map((d) => d.id).join(', ') || 'nenhuma'}.`;
      onInfo(message);
      await load();
      selected = [];
    } catch (e) {
      onError(e.message);
    } finally {
      busy = false;
    }
  }

  load();
</script>

<section class="vl-glass optional-tools">
  <h2>Mostrar no painel</h2>
  <p class="muted">Apps de tarefas e notas que aparecem no painel, instalados pelo mesmo caminho da Loja. A senha e o login de cada um são os próprios do app: a integração com o login do VerticeLab ainda não existe.</p>
  {#if installed === null}
    <Loading text="Lendo as ferramentas…" />
  {:else}
    <ul class="tool-list">
      {#each OPTIONAL_TOOLS as tool (tool.id)}
        <li>
          <label>
            <input type="checkbox" value={tool.id} bind:group={selected} disabled={installed[tool.id] || busy} />
            <strong>{tool.name}</strong>
            {#if installed[tool.id]}<span class="badge">instalado</span>{/if}
          </label>
          <p class="muted">{tool.summary}</p>
          <p class="muted small">Login: {tool.login}. {tool.loginNote}</p>
          <p class="muted small">Origem: {tool.source}</p>
        </li>
      {/each}
    </ul>
    <button class="vl-btn vl-btn-primary" type="button" on:click={install} disabled={busy || !selected.length}>
      {#if busy}<Loading inline text={message} />{:else}Instalar marcadas{/if}
    </button>
  {/if}
</section>

<style>
  .optional-tools { padding: 18px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; gap: 10px; }
  h2 { margin: 0; font-size: 16px; }
  .tool-list { list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; gap: 12px; }
  .tool-list label { display: flex; gap: 8px; align-items: center; }
  .tool-list p { margin: 2px 0 0 24px; }
  .small { font-size: 12px; }
  .badge { font-size: 12px; color: var(--vl-green); }
</style>
