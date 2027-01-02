<script>
  import { onMount } from 'svelte';
  import { t } from '../lib/i18n.js';
  import SelfhIcon from '../template/components/SelfhIcon.svelte';
  import Loading from './Loading.svelte';
  import Collapsible from './Collapsible.svelte';
  import { countBadge } from '../lib/collapse.js';
  import { api } from '../lib/api.js';

  // Recebe o app escolhido; quem usa decide como abrir a instalação.
  export let onPick = () => {};
  // Sorteio atual. Quem fizer bind mantém as mesmas sugestões enquanto a tela estiver aberta.
  export let apps = null;

  let error = '';

  async function load() {
    error = '';
    try {
      apps = (await api('/api/catalog/suggestions?count=6')).apps;
    } catch (e) {
      error = $t('st.suggestions.unavailable').replace('{error}', e.message);
    }
  }
  onMount(() => { if (!apps) load(); });
</script>

{#if error || !apps || apps.length}
  <section class="suggestions" aria-label={$t('st.suggestions.title')}>
    <Collapsible id="sugestoes-instalar" title={$t('st.suggestions.title')} badge={apps ? countBadge(apps.length) : ''} forceOpen={!!error}>
    {#if error}
      <p class="sg-muted" role="alert">{error} <button class="vl-btn vl-btn-sm" type="button" on:click={load}>{$t('common.retry')}</button></p>
    {:else if !apps}
      <Loading text={$t('st.suggestions.choosing')} />
    {:else}
      <div class="sg-grid">
        {#each apps as item (item.id)}
          <button class="sg-card vl-glass" type="button" on:click={() => onPick(item)}>
            <SelfhIcon slug={item.id} url={item.icon} size={34} alt="" />
            <span class="sg-text">
              <strong>{item.name}</strong>
              {#if item.description}<span class="sg-desc">{item.description}</span>{/if}
            </span>
          </button>
        {/each}
      </div>
    {/if}
    </Collapsible>
  </section>
{/if}

<style>
  .suggestions { display: flex; flex-direction: column; gap: 12px; min-width: 0; }
  h2 { margin: 0; font-size: 16px; font-weight: 600; }
  p { margin: 0; }
  .sg-muted { font-size: 13px; color: var(--vl-text-muted); overflow-wrap: anywhere; }
  .sg-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 12px; }
  .sg-card {
    display: flex; align-items: center; gap: 12px; padding: 14px; border-radius: 10px;
    color: var(--vl-text); text-align: left; cursor: pointer; min-width: 0;
  }
  .sg-desc { font-size: 13px; line-height: 1.35; color: var(--vl-text-muted); overflow-wrap: anywhere; }
  .sg-card:hover { background: var(--vl-surface-hover); border-color: var(--vl-accent); }
  .sg-text { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
  .sg-text strong { font-size: 14px; overflow-wrap: anywhere; }

  /* No celular, uma coluna mais baixa: a descrição precisa da largura. */
  @media (max-width: 768px) {
    .sg-grid { grid-template-columns: minmax(0, 1fr); gap: 8px; }
    .sg-card { padding: 10px 12px; }
  }
</style>
