<script>
  import Loading from '../../components/Loading.svelte';
  // Tela genérica de formulário: valida, bloqueia o botão durante o envio e mostra o resultado.
  export let onSave = () => new Promise((resolve) => setTimeout(resolve, 700));

  let name = '', port = '', restart = true;
  let sent = false, saving = false, result = null;
  $: errors = {
    name: /^[a-z0-9][a-z0-9-]{1,40}$/.test(name) ? '' : 'Use de 2 a 41 letras minúsculas, números ou traço.',
    port: /^\d+$/.test(port) && +port >= 1 && +port <= 65535 ? '' : 'Use um número de 1 a 65535.',
  };

  async function submit() {
    sent = true;
    result = null;
    if (errors.name || errors.port) return;
    saving = true;
    try {
      await onSave({ name, port: Number(port), restart });
      result = { ok: true, text: 'Configuração salva.' };
    } catch (e) {
      result = { ok: false, text: e.message };
    } finally {
      saving = false;
    }
  }
</script>

<form class="screen" novalidate on:submit|preventDefault={submit}>
  <h2>Novo app</h2>
  <label class="vl-field">
    <span>Nome do app</span>
    <input class="vl-input" bind:value={name} placeholder="audiobookshelf" aria-invalid={sent && !!errors.name} />
    {#if sent && errors.name}<small class="vl-error">{errors.name}</small>{/if}
  </label>
  <label class="vl-field">
    <span>Porta</span>
    <input class="vl-input" inputmode="numeric" bind:value={port} placeholder="8080" aria-invalid={sent && !!errors.port} />
    {#if sent && errors.port}<small class="vl-error">{errors.port}</small>{/if}
  </label>
  <label class="vl-switch"><input type="checkbox" bind:checked={restart} /> Reiniciar sozinho se parar</label>
  {#if result}<div class="vl-alert" class:vl-alert-green={result.ok} class:vl-alert-red={!result.ok} role="status">{result.text}</div>{/if}
  <div class="actions"><button class="vl-btn vl-btn-primary" disabled={saving}>{#if saving}<Loading inline text="Salvando…" />{:else}Salvar{/if}</button></div>
</form>

<style>
  .screen { display: flex; flex-direction: column; gap: 14px; max-width: 460px; }
  h2 { margin: 0; font-size: 18px; }
  .actions { display: flex; justify-content: flex-end; }
</style>
