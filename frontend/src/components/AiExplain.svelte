<script>
  // Pede a explicação de um alerta ou de um trecho de log à IA. Só aparece com a IA ligada e para administrador.
  // Fluxo: 1) mostra o texto já limpo num campo editável; 2) a pessoa confere e apaga o que quiser;
  // 3) só envia com o botão de confirmação. O servidor limpa de novo. A resposta sai como texto, nunca como HTML.
  import { onMount } from 'svelte';
  import { apiPost } from '../lib/api.js';
  import { aiStatus } from '../lib/ai.js';

  export let text = '';
  export let label = 'Explicar';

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
    <button type="button" class="ghost" on:click={prepare} disabled={busy || !text}>{label}</button>
  {:else}
    <div class="ai-explain" role="group" aria-label="Explicação da IA">
      <p class="muted">Confira o texto antes de enviar. {removed ? `${removed} trecho(s) já foram removidos (senhas, tokens, endereços).` : 'Nada foi removido.'} Apague o que não deve sair.</p>
      <textarea bind:value={draft} rows="6" aria-label="Texto a enviar para a IA"></textarea>
      <p class="muted">{draft.length} de {limit} caracteres</p>
      {#if tooLong}<p class="error" role="alert">O texto passou do limite. Apague um pouco.</p>{/if}
      <div class="row">
        <button type="button" on:click={send} disabled={busy || tooLong || !draft.trim()}>Enviar para a IA</button>
        <button type="button" class="ghost" on:click={close} disabled={busy}>Cancelar</button>
      </div>
      {#if answer !== null}
        <h4>Resposta da IA</h4>
        <p class="answer">{answer}</p>
        <details><summary>Texto que saiu do servidor</summary><pre>{sent}</pre></details>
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
