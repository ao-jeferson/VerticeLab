<script>
  import { onMount } from 'svelte';
  import { HardDrive } from 'lucide-svelte';
  import { api, apiPost } from '../../../lib/api.js';
  import Loading from '../../../components/Loading.svelte';
  import PasswordDialog from '../../../components/PasswordDialog.svelte';

  export let onDone = () => {};

  let usage = null, failed = false, unusedImages = false;
  let asking = false, busy = false, error = '', message = '';

  const size = (bytes) => bytes >= 1e9
    ? `${(bytes / 1e9).toLocaleString('pt-BR', { maximumFractionDigits: 1 })} GB`
    : `${Math.round(bytes / 1e6)} MB`;

  async function load() {
    failed = false;
    try { usage = await api('/api/host/docker'); } catch { failed = true; }
  }

  async function clean(password) {
    busy = true; error = '';
    try {
      message = (await apiPost('/api/host/docker/clean', { password, unused_images: unusedImages })).message;
      asking = false;
      unusedImages = false;
      await load();
      onDone();
    } catch (e) { error = e.message; }
    finally { busy = false; }
  }

  onMount(load);
  $: unusedSize = (usage?.unused ?? []).reduce((sum, i) => sum + i.size, 0);
</script>

<div class="panel vl-glass">
  <div class="panel-head"><h3><HardDrive size={16} /> Espaço do Docker</h3></div>
  {#if failed}
    <p class="msg-error" role="alert">Não foi possível ler o espaço usado pelo Docker.</p>
    <div><button class="vl-btn" on:click={load}>Tentar de novo</button></div>
  {:else if !usage}
    <Loading inline text="Calculando o espaço usado…" />
  {:else}
    <p>As imagens ocupam {size(usage.total)}. Volumes e containers não são apagados, nem os parados.</p>
    <ul>
      <li><span>Cache de build</span><span class="muted">{size(usage.cache)}</span></li>
      <li><span>Sobras de imagens antigas ({usage.leftovers.count})</span><span class="muted">{size(usage.leftovers.size)}</span></li>
      <li>
        <label><input type="checkbox" bind:checked={unusedImages} disabled={!usage.unused.length} /> Imagens que nenhum container usa ({usage.unused.length})</label>
        <span class="muted">{size(unusedSize)}</span>
      </li>
    </ul>
    {#if usage.unused.length}
      <details><summary>Ver imagens sem uso</summary>
        <ul class="images">{#each usage.unused as i (i.name)}<li><span>{i.name}</span><span class="muted">{size(i.size)}</span></li>{/each}</ul>
      </details>
    {/if}
    {#if message}<p class="msg-ok" role="status">{message}</p>{/if}
    <div><button class="vl-btn" on:click={() => { asking = true; error = ''; message = ''; }}>Limpar</button></div>
  {/if}
</div>

{#if asking}
  <PasswordDialog
    title="Limpar o Docker"
    text={unusedImages
      ? 'Apaga o cache, as sobras e as imagens sem uso. Voltar um app a uma versão antiga vai baixar a imagem de novo. Imagens criadas neste servidor precisam ser recriadas.'
      : 'Apaga o cache de build e as sobras de imagens antigas. A próxima atualização do painel demora mais.'}
    button="Limpar agora" {busy} {error} onConfirm={clean} onCancel={() => (asking = false)} />
{/if}

<style>
  .panel { padding: 18px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; gap: 12px; }
  .panel-head h3 { margin: 0; display: flex; align-items: center; gap: 8px; font-size: 15px; }
  p { margin: 0; font-size: 13.5px; }
  .muted { color: var(--vl-text-muted); white-space: nowrap; }
  .msg-error { color: var(--vl-red); }
  .msg-ok { color: var(--vl-green); }
  ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; font-size: 13px; }
  li { display: flex; justify-content: space-between; gap: 12px; }
  li label { display: flex; align-items: center; gap: 8px; }
  .images { margin-top: 8px; }
  .images span:first-child { overflow-wrap: anywhere; }
  details { font-size: 13px; }
  summary { cursor: pointer; }
</style>
