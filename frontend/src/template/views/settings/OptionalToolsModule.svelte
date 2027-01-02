<script>
  // Ferramentas integradas opcionais: instalar ou remover depois, sem passar pelo assistente.
  import { api } from '../../../lib/api.js';
  import { t } from '../../../lib/i18n.js';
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
    message = $t('cfg.tools.starting');
    try {
      const res = await installOptionalTools(selected, { onStep: (id, step) => (message = `${id}: ${step}…`) });
      message = res.stopped
        ? $t('cfg.tools.stoppedAt').replace('{at}', res.at).replace('{reason}', res.stopped)
        : $t('cfg.tools.installedList').replace('{apps}', res.done.filter((d) => d.state === 'instalado').map((d) => d.id).join(', ') || $t('cfg.tools.noneInstalled'));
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
  <h2>{$t('cfg.tools.title')}</h2>
  <p class="muted">{$t('cfg.tools.help')}</p>
  {#if installed === null}
    <Loading text={$t('cfg.tools.reading')} />
  {:else}
    <ul class="tool-list">
      {#each OPTIONAL_TOOLS as tool (tool.id)}
        <li>
          <label>
            <input type="checkbox" value={tool.id} bind:group={selected} disabled={installed[tool.id] || busy} />
            <strong>{tool.name}</strong>
            {#if installed[tool.id]}<span class="badge">{$t('cfg.tools.installed')}</span>{/if}
          </label>
          <p class="muted">{$t(tool.summaryKey)}</p>
          <p class="muted small">{$t('cfg.tools.loginLine').replace('{login}', $t(tool.loginKey)).replace('{note}', $t(tool.loginNoteKey))}</p>
          <p class="muted small">{$t('cfg.tools.origin').replace('{source}', $t(tool.sourceKey))}</p>
        </li>
      {/each}
    </ul>
    <button class="vl-btn vl-btn-primary" type="button" on:click={install} disabled={busy || !selected.length}>
      {#if busy}<Loading inline text={message} />{:else}{$t('cfg.tools.installSelected')}{/if}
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
