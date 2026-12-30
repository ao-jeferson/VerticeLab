<script>
  // Conexão com IA (primeiro corte). Só aparece para administrador e só quando a API de IA responde:
  // com o servidor em Python, a rota não existe e a seção simplesmente não é mostrada.
  import { onMount } from 'svelte';
  import { api, apiPost } from '../../../lib/api.js';

  let status = null, unavailable = false, testing = false, result = null, error = '';

  onMount(async () => {
    try { status = await api('/api/ai/status'); }
    catch { unavailable = true; }
  });

  async function test() {
    testing = true; result = null; error = '';
    try { result = await apiPost('/api/ai/test', {}, 'POST'); }
    catch (e) { error = e.message; }
    testing = false;
  }
</script>

{#if status}
  <section class="ai-module" aria-label="Conexão com IA">
    <h4>IA (primeiro corte)</h4>
    <p class="muted">Conexão com um provedor compatível com OpenAI. Fica desligada até AI_ENABLED=1 no infra/.env.</p>
    <dl>
      <dt>Situação</dt><dd>{status.enabled ? 'ligada' : 'desligada'}</dd>
      <dt>Endereço</dt><dd>{status.base_url || 'não definido'}</dd>
      <dt>Modelo</dt><dd>{status.model || 'não definido'}</dd>
      <dt>Chave</dt><dd>{status.has_key ? 'definida (não é mostrada)' : 'não definida'}</dd>
    </dl>
    <button class="vl-btn" on:click={test} disabled={testing || !status.enabled}>
      {testing ? 'Testando…' : 'Testar conexão'}
    </button>
    {#if !status.enabled}<p class="muted">Ligue a IA para testar a conexão.</p>{/if}
    {#if result?.ok}<p class="ok" role="status">Conexão ok: {result.modelos} modelo(s) listado(s).</p>{/if}
    {#if result && !result.ok}<p class="error" role="alert">{result.motivo}</p>{/if}
    {#if error}<p class="error" role="alert">{error}</p>{/if}
  </section>
{/if}
