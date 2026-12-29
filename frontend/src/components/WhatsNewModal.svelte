<script>
  // Abre uma vez por versão, depois de uma atualização. Mostra os destaques e as notas do CHANGELOG da versão instalada.
  import { onMount } from 'svelte';
  import Modal from './Modal.svelte';
  import { api } from '../lib/api.js';
  import { renderNotes } from '../lib/release-notes.js';
  import { locale } from '../lib/i18n.js';
  import { activeRoute, settingsSection } from '../template/store.js';
  import { shouldShow, markSeen, lastSeen, pick, highlightsFor, UI } from '../lib/novidades.js';

  let open = false;
  let version = '';
  let notes = '';
  let items = [];

  $: ui = UI[$locale] || UI.en;

  onMount(async () => {
    try {
      const data = await api('/api/host/release-notes');
      version = data.versao;
      if (!shouldShow(version, lastSeen())) return;
      items = highlightsFor(version);
      notes = data.versoes?.find((v) => v.instalada)?.texto || '';
      open = items.length > 0 || Boolean(notes);
    } catch {
      // Sem notas agora, a janela não abre. Na próxima carga tenta de novo.
    }
  });

  function finish() {
    markSeen(version);
    open = false;
  }

  function go(item) {
    activeRoute.set(item.route);
    if (item.section) settingsSection.set(item.section);
    finish();
  }
</script>

{#if open}
  <Modal title={ui.title} onClose={finish} wide={false}>
    <p class="version">{ui.version} {version}</p>
    {#if items.length}
      <ul class="highlights">
        {#each items as item}
          <li>
            <p>{pick(item.text, $locale)}</p>
            {#if item.route}
              <button type="button" class="vl-btn go" on:click={() => go(item)}>
                {ui.go}: {pick(item.place, $locale)}
              </button>
            {:else}
              <span class="place">{pick(item.place, $locale)}</span>
            {/if}
          </li>
        {/each}
      </ul>
    {:else}
      <p>{ui.empty}</p>
    {/if}
    {#if notes}
      <details class="notes-box">
        <summary>{ui.notes}</summary>
        <div class="notes">{@html renderNotes(notes)}</div>
      </details>
    {/if}
    <div class="footer">
      <button type="button" class="vl-btn" on:click={finish}>{ui.close}</button>
    </div>
  </Modal>
{/if}

<style>
  .version { margin: 0 0 12px; color: var(--vl-muted); font-size: 13px; }
  .highlights { list-style: none; margin: 0; padding: 0; display: grid; gap: 12px; }
  .highlights li { padding: 12px 14px; border: 1px solid var(--vl-border); border-radius: 12px; }
  .highlights p { margin: 0 0 8px; }
  .go, .place { font-size: 13px; }
  .place { color: var(--vl-muted); }
  .notes-box { margin-top: 16px; }
  .notes-box summary { cursor: pointer; font-weight: 600; }
  .notes { margin-top: 10px; font-size: 13px; }
  .notes :global(h4) { margin: 12px 0 6px; font-size: 14px; }
  .notes :global(ul) { margin: 0 0 8px; padding-left: 20px; }
  .footer { display: flex; justify-content: flex-end; margin-top: 18px; }
</style>
