<script>
  // Integração com IA do app (catálogo: campo ai). kind env: o painel injeta endpoint,
  // modelo e chave (segredo no Komodo). Outros kinds: mostra o caminho dentro do app,
  // sem injetar variável que ele ignora; o estado ligado/desligado fica nas etiquetas
  // do compose publicado (verticelab.ai.*), lido de volta na aba de detalhe.
  import { t } from '../lib/i18n.js';
  export let ai = {}; // metadado do catálogo
  export let form; // {enabled, model, endpoint, api_key}
  export let published = false;
  $: kind = ai?.kind ?? '';
</script>

{#if kind}
  <fieldset class="ai">
    <legend>{$t('store.ai.title')}</legend>
    <label class="check">
      <input type="checkbox" bind:checked={form.enabled} />
      {$t('store.ai.enable')}
    </label>
    {#if ai.note}<p class="muted">{ai.note}</p>{/if}
    {#if form.enabled}
      <div class="fields">
        <label>{$t('store.ai.model')}
          <select class="vl-select" bind:value={form.model}>
            <option value="rapido">rapido</option>
            <option value="geral">geral</option>
            <option value="codigo">codigo</option>
          </select>
        </label>
        <label>{$t('store.ai.endpoint')}
          <input class="vl-input" bind:value={form.endpoint} autocapitalize="none" spellcheck="false" />
        </label>
        {#if kind === 'env'}
          <label>{$t('store.ai.key')}
            <input class="vl-input" type="password" autocomplete="new-password" bind:value={form.api_key}
              placeholder={published ? $t('store.ai.keyKeep') : ''} />
          </label>
        {/if}
      </div>
      <p class="muted">
        {kind === 'env' ? $t('store.ai.envHelp') : $t('store.ai.appHelp')}
        {#if ai.docs}<a href={ai.docs} target="_blank" rel="noreferrer">{$t('store.ai.docs')}</a>{/if}
      </p>
    {/if}
  </fieldset>
{/if}

<style>
  fieldset.ai { display: grid; gap: 8px; border: 1px solid var(--vl-border); border-radius: 10px; padding: 12px; margin: 0; }
  legend { font-size: 13px; font-weight: 600; padding: 0 6px; }
  label { display: grid; gap: 6px; font-size: 13px; color: var(--vl-muted); }
  label.check { display: flex; align-items: center; gap: 8px; color: var(--vl-text); min-height: 44px; }
  .fields { display: grid; gap: 10px; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); }
  .muted { margin: 0; font-size: 13px; color: var(--vl-muted); overflow-wrap: anywhere; }
</style>
