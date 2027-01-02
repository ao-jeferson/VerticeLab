<script>
  // Pede a explicação de um alerta ou de um trecho de log à IA. Só aparece com a IA ligada e para administrador.
  // Fluxo: 1) mostra o texto já limpo num campo editável; 2) a pessoa confere e apaga o que quiser;
  // 3) só envia com o botão de confirmação. O servidor limpa de novo. A resposta sai como texto, nunca como HTML.
  import { onMount } from 'svelte';
  import { apiPost } from '../lib/api.js';
  import { aiStatus } from '../lib/ai.js';
  import { t } from '../lib/i18n.js';

  export let text = '';
  export let label = null;
  $: labelText = label ?? $t('op.aiExplain');

  let enabled = false;
  let draft = null, removed = 0, limit = 8000;
  let answer = null, sent = '', busy = false, error = '';

  onMount(async () => {
    const s = await aiStatus();
    enabled = Boolean(s?.enabled);
  });

  async function prepare() {
    busy = true; error = ''; answer = null;
    try {
      const r = await apiPost('/api/ai/preview', { texto: text });
      draft = r.texto; removed = r.removidos; limit = r.limite;
    } catch (e) { error = e.message; }
    busy = false;
  }

  async function send() {
    busy = true; error = '';
    try {
      const r = await apiPost('/api/ai/explain', { texto: draft });
      if (r.ok) { answer = r.resposta; sent = r.enviado; }
      else { error = r.motivo; }
    } catch (e) { error = e.message; }
    busy = false;
  }

  function close() { draft = null; answer = null; error = ''; }
  $: tooLong = draft !== null && draft.length > limit;
</script>

{#if enabled}
  {#if draft === null}
    <button type="button" class="ghost" on:click={prepare} disabled={busy || !text}>{labelText}</button>
  {:else}
    <div class="ai-explain" role="group" aria-label={$t('op.aiGroupAria')}>
      <p class="muted">{$t('op.aiCheckBefore')} {removed ? $t('op.aiRemoved').replace('{count}', removed) : $t('op.aiNothingRemoved')} {$t('op.aiDeleteWhat')}</p>
      <textarea bind:value={draft} rows="6" aria-label={$t('op.aiTextAria')}></textarea>
      <p class="muted">{$t('op.aiChars').replace('{count}', draft.length).replace('{limit}', limit)}</p>
      {#if tooLong}<p class="error" role="alert">{$t('op.aiTooLong')}</p>{/if}
      <div class="row">
        <button type="button" on:click={send} disabled={busy || tooLong || !draft.trim()}>{$t('op.aiSend')}</button>
        <button type="button" class="ghost" on:click={close} disabled={busy}>{$t('op.cancel')}</button>
      </div>
      {#if answer !== null}
        <h4>{$t('op.aiAnswer')}</h4>
        <p class="answer">{answer}</p>
        <details><summary>{$t('op.aiSentText')}</summary><pre>{sent}</pre></details>
      {/if}
    </div>
  {/if}
  {#if error}<p class="error" role="alert">{error}</p>{/if}
{/if}

<style>
  .ai-explain { display: grid; gap: 0.4rem; margin-top: 0.4rem; }
  textarea { width: 100%; font: inherit; }
  .row { display: flex; gap: 0.5rem; flex-wrap: wrap; }
  .answer { white-space: pre-wrap; }
  pre { white-space: pre-wrap; word-break: break-word; }
</style>
